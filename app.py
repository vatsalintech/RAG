"""PDF Summarizer web application."""

from __future__ import annotations

import os
import threading
import uuid
from datetime import datetime
from io import BytesIO
from typing import Dict, List

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_file

from export_utils import build_export_pdf, build_export_text
from pdf_utils import PdfError, extract_document, human_size, validate_upload
from storage import ACTIVE_PROGRESS, INTERRUPTED_MESSAGE
from storage import cleanup_expired, delete_document as delete_stored_document
from storage import interrupted_progress, load_all_documents, load_document
from storage import save_document, save_meta
from summarizer import SummarizerError, summarize_pages


load_dotenv()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

DOCUMENTS: Dict[str, Dict] = {}
JOB_LOCKS: Dict[str, threading.Lock] = {}
VALID_LENGTHS = {"short", "medium", "detailed"}
VALID_SCOPES = {"document", "page", "pages"}
STORE_LOCK = threading.Lock()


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
    return bool(lock and lock.locked())


def cleanup_store() -> None:
    keep_ids = {doc_id for doc_id in list(DOCUMENTS) if _job_is_active(doc_id)}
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
    DOCUMENTS.update(loaded)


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
    return {
        "id": document["id"],
        "filename": document["filename"],
        "sizeBytes": document["sizeBytes"],
        "sizeLabel": document["sizeLabel"],
        "pageCount": document["pageCount"],
        "pages": document["pages"],
        "uploadedAt": document["uploadedAt"],
        "totalWords": document["totalWords"],
        "lastResult": document.get("lastResult"),
        "progress": document.get("progress"),
    }


def resolve_pages(document: Dict, payload: Dict) -> List[int]:
    scope = payload.get("scope", "document")
    page_count = document["pageCount"]

    if scope not in VALID_SCOPES:
        raise PdfError("Choose a valid summary scope: entire document, one page, or selected pages.")

    if scope == "document":
        return list(range(1, page_count + 1))

    if scope == "page":
        try:
            page = int(payload.get("page"))
        except (TypeError, ValueError) as exc:
            raise PdfError("Choose a valid page number.") from exc
        if page < 1 or page > page_count:
            raise PdfError(f"Page {page} is outside this document (1-{page_count}).")
        return [page]

    raw_pages = payload.get("pages") or []
    if not isinstance(raw_pages, list) or not raw_pages:
        raise PdfError("Select at least one page to summarize.")

    pages = []
    for value in raw_pages:
        try:
            page = int(value)
        except (TypeError, ValueError) as exc:
            raise PdfError("Selected pages must be valid numbers.") from exc
        if page < 1 or page > page_count:
            raise PdfError(f"Page {page} is outside this document (1-{page_count}).")
        if page not in pages:
            pages.append(page)
    pages.sort()
    return pages


def _set_progress(document: Dict, progress: Dict) -> None:
    current = document.get("progress") or {}
    document["progress"] = {
        "status": progress.get("status") or current.get("status") or "running",
        "message": progress.get("message") or current.get("message") or "",
        "current": progress.get("current", current.get("current", 0)),
        "total": progress.get("total", current.get("total", 1)),
        "error": progress.get("error"),
        "result": progress.get("result", current.get("result")),
    }


def _run_summary_job(doc_id: str, pages: List[int], length: str, scope: str) -> None:
    document = get_document(doc_id)

    def progress(update: Dict) -> None:
        _set_progress(document, update)

    try:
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


@app.errorhandler(413)
def too_large(_error):
    return error_response("This PDF is larger than 25 MB. Please upload a smaller file.", 413)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/documents", methods=["POST"])
def upload_document():
    uploaded = request.files.get("file")
    if uploaded is None:
        return error_response("Please choose a PDF file to upload.")

    filename = os.path.basename(uploaded.filename or "")
    data = uploaded.read()
    try:
        validate_upload(filename, data)
        page_count, pages = extract_document(data)
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)

    cleanup_store()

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
    }
    persist_document(document, write_pdf=True)
    return jsonify({"ok": True, "document": public_document(document)})


@app.route("/api/documents/<doc_id>", methods=["GET"])
def document_meta(doc_id: str):
    try:
        document = get_document(doc_id)
        touch_document(document)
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
    if not existed:
        return error_response("This document is no longer available.", 404)
    return jsonify({"ok": True})


@app.route("/api/documents/<doc_id>/summarize", methods=["POST"])
def summarize_document(doc_id: str):
    lock = None
    acquired = False
    try:
        document = get_document(doc_id)
        payload = request.get_json(silent=True) or {}
        length = payload.get("length", "medium")
        if length not in VALID_LENGTHS:
            raise PdfError("Choose a short, medium, or detailed summary.")
        pages = resolve_pages(document, payload)
        scope = payload.get("scope", "document")
        lock = _lock_for(doc_id)
        if not lock.acquire(blocking=False):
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

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        acquired = False
        return jsonify({"ok": True, "started": True, "progress": document.get("progress")})
    except SummarizerError as exc:
        return error_response(exc.message, exc.status_code)
    except PdfError as exc:
        return error_response(exc.message, exc.status_code)
    finally:
        if acquired and lock is not None:
            lock.release()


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
    return jsonify({"ok": True, "progress": progress})


@app.route("/api/documents/<doc_id>/export", methods=["POST"])
def export_summary(doc_id: str):
    try:
        document = get_document(doc_id)
        payload = request.get_json(silent=True) or {}
        fmt = (payload.get("format") or "txt").lower()
        if fmt not in {"txt", "pdf"}:
            raise PdfError("Export format must be txt or pdf.")
        result = document.get("lastResult")
        if not result:
            raise PdfError("Generate a summary before exporting.")
        stem = os.path.splitext(document["filename"])[0]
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


load_persisted_documents()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
