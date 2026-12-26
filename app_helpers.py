"""Pure payload-shaping, validation, and JSON helpers for the Flask app."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from pdf_utils import PdfError
from security import redact_chat_history, redact_pages, redact_result


VALID_LENGTHS = {"short", "medium", "detailed"}
VALID_SCOPES = {"document", "page", "pages", "all"}
VALID_CHAT_SCOPES = {"document", "all"}


def public_progress(progress: Optional[Dict]) -> Optional[Dict]:
    if not progress:
        return progress
    cleaned = dict(progress)
    if cleaned.get("result"):
        cleaned["result"] = redact_result(cleaned["result"])
    return cleaned


def document_summary(document: Dict) -> Dict:
    return {
        "id": document["id"],
        "filename": document["filename"],
        "sizeBytes": document["sizeBytes"],
        "sizeLabel": document["sizeLabel"],
        "pageCount": document["pageCount"],
        "uploadedAt": document["uploadedAt"],
        "totalWords": document["totalWords"],
        "ragStatus": document.get("ragStatus") or ("ready" if document.get("index") else "pending"),
        "ragError": document.get("ragError"),
    }


def public_document(
    document: Dict,
    *,
    library_chat_history: List[Dict],
    library_result: Optional[Dict],
) -> Dict:
    return {
        "id": document["id"],
        "filename": document["filename"],
        "sizeBytes": document["sizeBytes"],
        "sizeLabel": document["sizeLabel"],
        "pageCount": document["pageCount"],
        "pages": redact_pages(document["pages"]),
        "uploadedAt": document["uploadedAt"],
        "totalWords": document["totalWords"],
        "lastResult": redact_result(document.get("lastResult")),
        "progress": public_progress(document.get("progress")),
        "ragStatus": document.get("ragStatus") or ("ready" if document.get("index") else "pending"),
        "ragError": document.get("ragError"),
        "chatHistory": redact_chat_history(document.get("chatHistory") or []),
        "libraryChatHistory": redact_chat_history(library_chat_history),
        "libraryResult": redact_result(library_result),
    }


def resolve_pages(document: Dict, payload: Dict) -> List[int]:
    scope = payload.get("scope", "document")
    page_count = document["pageCount"]

    if scope not in VALID_SCOPES:
        raise PdfError(
            "Choose a valid summary scope: entire document, one page, selected pages, or all uploaded PDFs."
        )

    if scope == "all":
        return []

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


def set_progress(document: Dict, progress: Dict) -> None:
    current = document.get("progress") or {}
    document["progress"] = {
        "status": progress.get("status") or current.get("status") or "running",
        "message": progress.get("message") or current.get("message") or "",
        "current": progress.get("current", current.get("current", 0)),
        "total": progress.get("total", current.get("total", 1)),
        "error": progress.get("error"),
        "result": progress.get("result", current.get("result")),
    }


def assistant_history_entry(result: Dict) -> Dict:
    return {
        "role": "assistant",
        "text": result["answer"],
        "scope": result.get("scope") or "document",
        "pages": result.get("pages") or [],
        "sources": result.get("sources") or [],
        "citations": result.get("citations") or [],
        "confidence": result.get("confidence"),
        "abstained": result.get("abstained"),
        "contradictions": result.get("contradictions") or [],
        "grounded": result.get("grounded"),
    }


def read_json_file(path: Path, default):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_file(path: Path, payload) -> None:
    if not payload:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")
