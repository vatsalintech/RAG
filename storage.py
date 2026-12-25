"""Disk persistence for uploaded PDFs and their last summaries."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterable, Optional, Set


DEFAULT_STORE = Path(__file__).resolve().parent / "uploads"
DEFAULT_TTL_HOURS = 3
INTERRUPTED_MESSAGE = "The summary was interrupted. Please generate it again."
ACTIVE_PROGRESS = {"running", "retrying"}


def store_dir() -> Path:
    return Path(os.environ.get("PDF_SUMMARIZER_STORE") or DEFAULT_STORE)


def ttl_hours() -> float:
    raw = (os.environ.get("PDF_SUMMARIZER_TTL_HOURS") or str(DEFAULT_TTL_HOURS)).strip()
    try:
        value = float(raw)
    except ValueError:
        return float(DEFAULT_TTL_HOURS)
    return max(value, 0.0)


def document_dir(doc_id: str) -> Path:
    return store_dir() / doc_id


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    with open(tmp_path, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, path)


def _atomic_write_text(path: Path, text: str) -> None:
    _atomic_write_bytes(path, text.encode("utf-8"))


def _parse_time(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def interrupted_progress(previous: Optional[Dict] = None) -> Dict:
    previous = previous or {}
    return {
        "status": "error",
        "message": INTERRUPTED_MESSAGE,
        "current": previous.get("current", 0),
        "total": previous.get("total", 1),
        "error": INTERRUPTED_MESSAGE,
        "result": None,
    }


def recover_progress(progress: Optional[Dict]) -> Optional[Dict]:
    if not progress:
        return None
    if progress.get("status") in ACTIVE_PROGRESS:
        return interrupted_progress(progress)
    return progress


def save_pdf(document: Dict) -> None:
    folder = document_dir(document["id"])
    folder.mkdir(parents=True, exist_ok=True)
    _atomic_write_bytes(folder / "source.pdf", document["bytes"])


def save_meta(document: Dict) -> None:
    folder = document_dir(document["id"])
    folder.mkdir(parents=True, exist_ok=True)
    meta = {
        key: value
        for key, value in document.items()
        if key not in {"bytes", "progress", "index"}
    }
    _atomic_write_text(folder / "meta.json", json.dumps(meta, ensure_ascii=True, indent=2))


def save_index(doc_id: str, index: Dict) -> None:
    folder = document_dir(doc_id)
    folder.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(folder / "index.json", json.dumps(index, ensure_ascii=True))


def load_index(doc_id: str) -> Optional[Dict]:
    path = document_dir(doc_id) / "index.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not data.get("chunks"):
        return None
    return data


def save_document(document: Dict, write_pdf: bool = True) -> None:
    pdf_path = document_dir(document["id"]) / "source.pdf"
    if write_pdf or not pdf_path.is_file():
        save_pdf(document)
    save_meta(document)
    if document.get("index"):
        save_index(document["id"], document["index"])


def load_document(doc_id: str) -> Optional[Dict]:
    folder = document_dir(doc_id)
    meta_path = folder / "meta.json"
    pdf_path = folder / "source.pdf"
    if not meta_path.is_file() or not pdf_path.is_file():
        return None
    try:
        document = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    document["bytes"] = pdf_path.read_bytes()
    document.setdefault("lastResult", None)
    document["progress"] = recover_progress(document.get("progress"))
    document.setdefault("lastAccessedAt", document.get("uploadedAt"))
    document.setdefault("chatHistory", [])
    document["index"] = load_index(doc_id)
    if document["index"]:
        document["ragStatus"] = "ready"
        document["ragError"] = None
    else:
        document.setdefault("ragStatus", "pending")
        document.setdefault("ragError", None)
    return document


def load_all_documents() -> Dict[str, Dict]:
    root = store_dir()
    documents: Dict[str, Dict] = {}
    if not root.is_dir():
        return documents
    for folder in root.iterdir():
        if not folder.is_dir() or folder.name.startswith("."):
            continue
        document = load_document(folder.name)
        if document:
            documents[document["id"]] = document
    return documents


def delete_document(doc_id: str) -> None:
    folder = document_dir(doc_id)
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)


def existing_ids() -> Iterable[str]:
    root = store_dir()
    if not root.is_dir():
        return []
    return [folder.name for folder in root.iterdir() if folder.is_dir()]


def _folder_timestamp(folder: Path) -> Optional[datetime]:
    meta_path = folder / "meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            meta = {}
        parsed = _parse_time(meta.get("lastAccessedAt")) or _parse_time(meta.get("uploadedAt"))
        if parsed:
            return parsed
    try:
        return datetime.fromtimestamp(folder.stat().st_mtime)
    except OSError:
        return None


def cleanup_expired(keep_ids: Optional[Set[str]] = None, now: Optional[datetime] = None) -> int:
    root = store_dir()
    if not root.is_dir():
        return 0

    keep_ids = keep_ids or set()
    cutoff = (now or datetime.now()) - timedelta(hours=ttl_hours())
    removed = 0

    for path in list(root.iterdir()):
        if path.name.startswith(".") or path.name == ".gitkeep":
            continue
        if path.is_file() and path.suffix == ".tmp":
            path.unlink(missing_ok=True)
            continue
        if not path.is_dir():
            continue
        if path.name in keep_ids:
            continue

        meta_path = path / "meta.json"
        pdf_path = path / "source.pdf"
        incomplete = not meta_path.is_file() or not pdf_path.is_file()
        stamp = _folder_timestamp(path)
        expired = stamp is None or stamp < cutoff
        if incomplete or expired:
            shutil.rmtree(path, ignore_errors=True)
            removed += 1
            continue

        for leftover in path.glob("*.tmp"):
            leftover.unlink(missing_ok=True)

    return removed
