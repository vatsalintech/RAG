"""AskPDF web application."""

from __future__ import annotations

import os
import threading
import uuid
from datetime import datetime
from io import BytesIO
from typing import Dict, List

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_file

from app_helpers import (
    VALID_CHAT_SCOPES,
    VALID_LENGTHS,
    VALID_SCOPES,
    assistant_history_entry as _assistant_history_entry,
    document_summary,
    public_document as _shape_public_document,
    public_progress as _public_progress,
    read_json_file,
    resolve_pages,
    set_progress as _set_progress,
    write_json_file,
)
from export_utils import build_export_pdf, build_export_text
from pdf_utils import PdfError, extract_document, human_size, validate_upload
from storage import ACTIVE_PROGRESS, INTERRUPTED_MESSAGE
from storage import cleanup_expired, delete_document as delete_stored_document
from storage import interrupted_progress, load_all_documents, load_document
from storage import save_document, save_index, save_meta, store_dir
from cache import (
    invalidate_library_query_cache,
    invalidate_query_cache,
    load_library_query_cache,
    load_query_cache,
    save_library_query_cache,
    save_query_cache,
)
from rag import RagError, ask_document, build_index, combine_indices, pages_text
from rag import _chat_model, _embed_model
from security import SecurityError, redact_chat_history, redact_result
from summarizer import SummarizerError, summarize_library, summarize_pages


load_dotenv()

MAX_FILES = 20
MAX_FILE_BYTES = 25 * 1024 * 1024

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILES * MAX_FILE_BYTES

DOCUMENTS: Dict[str, Dict] = {}
JOB_LOCKS: Dict[str, threading.Lock] = {}
INDEX_LOCKS: Dict[str, threading.Lock] = {}
STORE_LOCK = threading.Lock()
LIBRARY_LOCK = threading.Lock()
LIBRARY_RESULT: Dict | None = None
LIBRARY_CHAT_HISTORY: List[Dict] = []


def error_response(message: str, status_code: int = 400):
    return jsonify({"ok": False, "error": message}), status_code


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _lock_for(doc_id: str) -> threading.Lock:
    with STORE_LOCK:
        lock = JOB_LOCKS.get(doc_id)
        if lock is None:
            lock = threading.Lock()
            JOB_LOCKS[doc_id] = lock
        return lock


def _job_is_active(doc_id: str) -> bool:
    lock = JOB_LOCKS.get(doc_id)
    index_lock = INDEX_LOCKS.get(doc_id)
    return bool((lock and lock.locked()) or (index_lock and index_lock.locked()))


def _index_lock_for(doc_id: str) -> threading.Lock:
    with STORE_LOCK:
        lock = INDEX_LOCKS.get(doc_id)
        if lock is None:
            lock = threading.Lock()
            INDEX_LOCKS[doc_id] = lock
        return lock


def cleanup_store() -> None:
    keep_ids = {doc_id for doc_id in list(DOCUMENTS) if _job_is_active(doc_id)}
    if LIBRARY_LOCK.locked():
        keep_ids.update(DOCUMENTS)
    cleanup_expired(keep_ids=keep_ids)
    for doc_id in list(DOCUMENTS):
        if doc_id not in keep_ids and not (document_dir_exists(doc_id)):
            DOCUMENTS.pop(doc_id, None)


def document_dir_exists(doc_id: str) -> bool:
    return load_document(doc_id) is not None


def load_persisted_documents() -> None:
    cleanup_expired()
    DOCUMENTS.clear()
    loaded = load_all_documents()
    for document in loaded.values():
        document["progress"] = recover_if_stale(document)
        if document.get("ragStatus") == "indexing":
            document["ragStatus"] = "pending"
    DOCUMENTS.update(loaded)
    load_library_result()
    load_library_chat_history()
    for document in list(DOCUMENTS.values()):
        ensure_index(document)


def recover_if_stale(document: Dict) -> Dict:
    progress = document.get("progress")
    if progress and progress.get("status") in ACTIVE_PROGRESS and not _job_is_active(document["id"]):
        return interrupted_progress(progress)
    return progress


def get_document(doc_id: str) -> Dict:
    document = DOCUMENTS.get(doc_id)
    if not document:
        document = load_document(doc_id)
        if document:
            DOCUMENTS[doc_id] = document
    if not document:
        raise PdfError("This document is no longer available. Please upload the PDF again.", 404)
    document["progress"] = recover_if_stale(document)
    return document


def persist_document(document: Dict, write_pdf: bool = False) -> None:
    DOCUMENTS[document["id"]] = document
    save_document(document, write_pdf=write_pdf)


def persist_meta(document: Dict) -> None:
    DOCUMENTS[document["id"]] = document
    save_meta(document)


def touch_document(document: Dict) -> None:
    document["lastAccessedAt"] = _now()
    persist_meta(document)


def public_document(document: Dict) -> Dict:
    return _shape_public_document(
        document,
        library_chat_history=LIBRARY_CHAT_HISTORY,
        library_result=LIBRARY_RESULT,
    )


def index_document(document: Dict) -> None:
    document["ragStatus"] = "indexing"
    document["ragError"] = None
    persist_meta(document)
    try:
        index = build_index(document["pages"])
        document["index"] = index
        save_index(document["id"], index)
        invalidate_query_cache(document["id"])
        document["ragStatus"] = "ready"
        document["ragError"] = None
        persist_meta(document)
    except RagError as exc:
        document["ragStatus"] = "error"
        document["ragError"] = exc.message
        persist_meta(document)
    except Exception:
        document["ragStatus"] = "error"
        document["ragError"] = "Could not prepare this PDF for questions. Please try again."
        persist_meta(document)


def ensure_index(document: Dict) -> None:
    if document.get("index") and document.get("ragStatus") == "ready":
        return
    if document.get("ragStatus") == "indexing" and _index_lock_for(document["id"]).locked():
        return
    lock = _index_lock_for(document["id"])
    if not lock.acquire(blocking=False):
        return

    def worker() -> None:
        try:
            current = DOCUMENTS.get(document["id"]) or document
            if current.get("index") and current.get("ragStatus") == "ready":
                return
            index_document(current)
        finally:
            lock.release()

    document["ragStatus"] = "indexing"
    thread = threading.Thread(target=worker, daemon=True)
    thread.start()


def _library_summary_path():
    return store_dir() / "library-summary.json"


def load_library_result() -> None:
    global LIBRARY_RESULT
    data = read_json_file(_library_summary_path(), None)
    LIBRARY_RESULT = data if isinstance(data, dict) and data.get("summary") else None


def save_library_result(result: Dict | None) -> None:
    global LIBRARY_RESULT
    LIBRARY_RESULT = result
    write_json_file(_library_summary_path(), result)


def _library_chat_path():
    return store_dir() / "library-chat.json"


def load_library_chat_history() -> None:
    global LIBRARY_CHAT_HISTORY
    data = read_json_file(_library_chat_path(), [])
    LIBRARY_CHAT_HISTORY = data if isinstance(data, list) else []


def save_library_chat_history(history: List[Dict]) -> None:
    global LIBRARY_CHAT_HISTORY
    LIBRARY_CHAT_HISTORY = list(history[-20:])
    write_json_file(_library_chat_path(), LIBRARY_CHAT_HISTORY)


def _run_summary_job(doc_id: str, pages: List[int], length: str, scope: str) -> None:
    document = get_document(doc_id)

    def progress(update: Dict) -> None:
        _set_progress(document, update)

    try:
        if scope == "all":
            documents = _current_documents()
            result = summarize_library(documents, length=length, progress=progress)
        else:
            result = summarize_pages(document["pages"], pages, length=length, progress=progress)
        if not result["summary"]:
            raise PdfError("Not enough readable text was found to build a summary.")
        payload_out = {
            "scope": scope,
            "pages": pages,
            "length": length,
            **result,
        }
        document["lastResult"] = payload_out
        if scope == "all":
            save_library_result(payload_out)
        document["lastAccessedAt"] = _now()
        persist_meta(document)
        _set_progress(
            document,
            {
                "status": "done",
                "message": "Summary ready.",
                "current": 1,
                "total": 1,
                "result": payload_out,
                "error": None,
            },
        )
    except (SummarizerError, PdfError) as exc:
        _set_progress(
            document,
            {
                "status": "error",
                "message": exc.message,
                "error": exc.message,
                "result": None,
            },
        )
    except Exception:
        _set_progress(
            document,
            {
                "status": "error",
                "message": "Summary generation failed. Please try again.",
                "error": "Summary generation failed. Please try again.",
                "result": None,
            },
        )


def _current_documents() -> List[Dict]:
    cleanup_store()
    documents = list(DOCUMENTS.values())
    documents.sort(key=lambda item: item.get("uploadedAt") or "")
    return documents


def _collect_uploads():
    uploads = []
    seen = set()
    for key in ("files", "file"):
        for uploaded in request.files.getlist(key):
            marker = id(uploaded)
            if marker in seen:
                continue
            seen.add(marker)
            uploads.append(uploaded)
    return uploads


def _create_document(filename: str, data: bytes) -> Dict:
    page_count, pages = extract_document(data)
    doc_id = uuid.uuid4().hex
    uploaded_at = _now()
    document = {
        "id": doc_id,
        "filename": filename,
        "sizeBytes": len(data),
        "sizeLabel": human_size(len(data)),
        "pageCount": page_count,
        "pages": pages,
        "bytes": data,
        "uploadedAt": uploaded_at,
        "lastAccessedAt": uploaded_at,
        "totalWords": sum(page["wordCount"] for page in pages),
        "lastResult": None,
        "progress": None,
        "chatHistory": [],
        "ragStatus": "pending",
        "ragError": None,
        "index": None,
    }
    persist_document(document, write_pdf=True)
    ensure_index(document)
    return document


@app.errorhandler(413)
def too_large(_error):
    return error_response(
        "This upload is too large. Each PDF can be up to 25 MB, and you can upload up to 20 files.",
        413,
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/documents", methods=["GET"])
def list_documents():
    documents = _current_documents()
    return jsonify(
        {
            "ok": True,
            "documents": [document_summary(document) for document in documents],
            "count": len(documents),
            "maxFiles": MAX_FILES,
            "remaining": max(MAX_FILES - len(documents), 0),
        }
    )


@app.route("/api/documents", methods=["POST"])
def upload_document():
    uploads = _collect_uploads()
    if not uploads:
        return error_response("Please choose at least one PDF file to upload.")

    current = _current_documents()
    remaining = MAX_FILES - len(current)
    if remaining <= 0:
        return error_response("You can upload up to 20 PDFs. Remove a file before adding another.")
    if len(uploads) > remaining:
        return error_response(
            f"You can upload up to 20 PDFs. You can add {remaining} more file{'s' if remaining != 1 else ''}."
        )

    created = []
    errors = []
    for uploaded in uploads:
        filename = os.path.basename(uploaded.filename or "")
        data = uploaded.read()
        try:
            validate_upload(filename, data)
            created.append(_create_document(filename, data))
        except PdfError as exc:
            errors.append(
                {
                    "filename": filename or "untitled",
                    "error": exc.message,
                    "status_code": exc.status_code,
                }
            )

    if not created:
        first = errors[0] if errors else {"error": "Please choose at least one PDF file to upload.", "status_code": 400}
        return error_response(first["error"], first.get("status_code") or 400)

    documents = _current_documents()
    return jsonify(
        {
            "ok": True,
            "document": public_document(created[0]),
            "documents": [public_document(document) for document in created],
            "library": [document_summary(document) for document in documents],
            "errors": errors,
            "count": len(documents),
            "maxFiles": MAX_FILES,
            "remaining": max(MAX_FILES - len(documents), 0),
        }
    )


@app.route("/api/documents/<doc_id>", methods=["GET"])
def document_meta(doc_id: str):
    try:
        document = get_document(doc_id)
        touch_document(document)
        ensure_index(document)
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)
    return jsonify({"ok": True, "document": public_document(document)})


@app.route("/api/documents/<doc_id>/file", methods=["GET"])
def document_file(doc_id: str):
    try:
        document = get_document(doc_id)
        touch_document(document)
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)
    return send_file(
        BytesIO(document["bytes"]),
        mimetype="application/pdf",
        download_name=document["filename"],
        as_attachment=False,
    )


@app.route("/api/documents/<doc_id>", methods=["DELETE"])
def delete_document(doc_id: str):
    existed = doc_id in DOCUMENTS or load_document(doc_id) is not None
    DOCUMENTS.pop(doc_id, None)
    delete_stored_document(doc_id)
    JOB_LOCKS.pop(doc_id, None)
    INDEX_LOCKS.pop(doc_id, None)
    invalidate_library_query_cache()
    if not DOCUMENTS and not load_all_documents():
        save_library_chat_history([])
    if not existed:
        return error_response("This document is no longer available.", 404)
    return jsonify({"ok": True})


@app.route("/api/documents/<doc_id>/summarize", methods=["POST"])
def summarize_document(doc_id: str):
    lock = None
    acquired = False
    library_acquired = False
    try:
        document = get_document(doc_id)
        payload = request.get_json(silent=True) or {}
        length = payload.get("length", "medium")
        if length not in VALID_LENGTHS:
            raise PdfError("Choose a short, medium, or detailed summary.")
        pages = resolve_pages(document, payload)
        scope = payload.get("scope", "document")
        if scope == "all" and not _current_documents():
            raise PdfError("Upload at least one PDF before summarizing all documents.")
        if scope == "all":
            if not LIBRARY_LOCK.acquire(blocking=False):
                return error_response("A summary of all uploaded PDFs is already being generated.", 409)
            library_acquired = True
        lock = _lock_for(doc_id)
        if not lock.acquire(blocking=False):
            if library_acquired:
                LIBRARY_LOCK.release()
                library_acquired = False
            return error_response("A summary is already being generated for this document.", 409)
        acquired = True

        document["lastAccessedAt"] = _now()
        persist_meta(document)
        _set_progress(
            document,
            {
                "status": "running",
                "message": "Starting summary…",
                "current": 0,
                "total": 1,
                "error": None,
                "result": None,
            },
        )

        def worker() -> None:
            try:
                _run_summary_job(doc_id, pages, length, scope)
            finally:
                lock.release()
                if scope == "all" and LIBRARY_LOCK.locked():
                    LIBRARY_LOCK.release()

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        acquired = False
        library_acquired = False
        return jsonify({"ok": True, "started": True, "progress": _public_progress(document.get("progress"))})
    except SummarizerError as exc:
        return error_response(exc.message, exc.status_code)
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)
    finally:
        if acquired and lock is not None:
            lock.release()
        if library_acquired and LIBRARY_LOCK.locked():
            LIBRARY_LOCK.release()


@app.route("/api/documents/<doc_id>/progress", methods=["GET"])
def summary_progress(doc_id: str):
    try:
        document = get_document(doc_id)
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)
    progress = document.get("progress") or {
        "status": "idle",
        "message": "",
        "current": 0,
        "total": 1,
        "error": None,
        "result": document.get("lastResult"),
    }
    if progress.get("status") == "error" and progress.get("error") == INTERRUPTED_MESSAGE:
        document["progress"] = progress
    return jsonify({"ok": True, "progress": _public_progress(progress)})


@app.route("/api/documents/<doc_id>/export", methods=["POST"])
def export_summary(doc_id: str):
    try:
        document = get_document(doc_id)
        payload = request.get_json(silent=True) or {}
        fmt = (payload.get("format") or "txt").lower()
        if fmt not in {"txt", "pdf"}:
            raise PdfError("Export format must be txt or pdf.")
        result = redact_result(document.get("lastResult"))
        if not result:
            raise PdfError("Generate a summary before exporting.")
        stem = "all-pdfs" if result.get("scope") == "all" else os.path.splitext(document["filename"])[0]
        if fmt == "pdf":
            body = build_export_pdf(document, result)
            return send_file(
                BytesIO(body),
                mimetype="application/pdf",
                as_attachment=True,
                download_name=f"{stem}-summary.pdf",
            )
        body = build_export_text(document, result).encode("utf-8")
        return send_file(
            BytesIO(body),
            mimetype="text/plain",
            as_attachment=True,
            download_name=f"{stem}-summary.txt",
        )
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)


@app.route("/api/documents/<doc_id>/chat", methods=["DELETE"])
def clear_chat_route(doc_id: str):
    try:
        document = get_document(doc_id)
        payload = request.get_json(silent=True) or {}
        scope = str(request.args.get("scope") or payload.get("scope") or "document").strip().lower()
        if scope not in VALID_CHAT_SCOPES:
            raise PdfError("Choose a valid question scope: this PDF or all PDFs.")
        if scope == "all":
            save_library_chat_history([])
            return jsonify({"ok": True, "scope": "all", "chatHistory": []})
        document["chatHistory"] = []
        document["lastAccessedAt"] = _now()
        persist_meta(document)
        return jsonify({"ok": True, "scope": "document", "chatHistory": []})
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)


@app.route("/api/documents/<doc_id>/ask", methods=["POST"])
def ask_document_route(doc_id: str):
    try:
        document = get_document(doc_id)
        payload = request.get_json(silent=True) or {}
        question = str(payload.get("question") or "").strip()
        scope = str(payload.get("scope") or "document").strip().lower()
        if scope not in VALID_CHAT_SCOPES:
            raise RagError("Choose a valid question scope: this PDF or all PDFs.", 400)

        if scope == "all":
            documents = _current_documents()
            for item in documents:
                ensure_index(item)
            ready_docs = [
                item for item in documents if item.get("ragStatus") == "ready" and item.get("index")
            ]
            if not ready_docs:
                if any(item.get("ragStatus") in {"pending", "indexing"} for item in documents):
                    raise RagError("Your PDFs are still being prepared for questions. Try again in a moment.", 409)
                raise RagError("None of the uploaded PDFs are ready for questions.", 503)
            combined_index = combine_indices(ready_docs)
            combined_text = "\n".join(pages_text(item.get("pages") or []) for item in ready_docs)
            cache = load_library_query_cache(combined_index, _chat_model(), _embed_model())
            result = ask_document(
                combined_index,
                question,
                cache=cache,
                history=LIBRARY_CHAT_HISTORY,
                document_text=combined_text,
                scope="all",
            )
            save_library_query_cache(cache)
            history = list(LIBRARY_CHAT_HISTORY)
            history.append({"role": "user", "text": question, "scope": "all"})
            history.append(_assistant_history_entry(result))
            save_library_chat_history(history)
            document["lastAccessedAt"] = _now()
            persist_meta(document)
            return jsonify(
                {
                    "ok": True,
                    "scope": "all",
                    "result": result,
                    "readyCount": len(ready_docs),
                    "totalCount": len(documents),
                    "chatHistory": redact_chat_history(LIBRARY_CHAT_HISTORY),
                }
            )

        ensure_index(document)
        if document.get("ragStatus") != "ready" or not document.get("index"):
            if document.get("ragStatus") == "error":
                raise RagError(document.get("ragError") or "This PDF is not ready for questions.", 503)
            raise RagError("This PDF is still being prepared for questions. Try again in a moment.", 409)
        cache = load_query_cache(doc_id, document["index"], _chat_model(), _embed_model())
        result = ask_document(
            document["index"],
            question,
            cache=cache,
            history=document.get("chatHistory") or [],
            document_text=pages_text(document.get("pages") or []),
        )
        save_query_cache(doc_id, cache)
        history = list(document.get("chatHistory") or [])
        history.append({"role": "user", "text": question, "scope": "document"})
        history.append(_assistant_history_entry(result))
        document["chatHistory"] = history[-20:]
        document["lastAccessedAt"] = _now()
        persist_meta(document)
        return jsonify(
            {
                "ok": True,
                "scope": "document",
                "result": result,
                "chatHistory": redact_chat_history(document["chatHistory"]),
            }
        )
    except (RagError, SecurityError) as exc:
        return error_response(exc.message, exc.status_code)
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)


load_persisted_documents()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
