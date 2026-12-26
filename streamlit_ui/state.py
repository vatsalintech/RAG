"""Session state, config, upload ingestion, and indexing for the Streamlit UI."""

from __future__ import annotations

import hashlib
import os
import uuid
from typing import Dict, List, Optional

import streamlit as st
from dotenv import load_dotenv

from cache import cache_identity, empty_query_cache
from gemini_client import chat_model, embed_model
from pdf_utils import PdfError, extract_document, human_size, validate_upload
from rag import RagError, build_index


MAX_FILES = 20
_SECRET_KEYS = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_MODEL",
    "GEMINI_EMBED_MODEL",
    "GEMINI_FREE_TIER_RPM",
    "GEMINI_FREE_TIER_TPM",
    "ASKPDF_CONFIDENTIAL_TERMS",
)


def load_runtime_config() -> None:
    load_dotenv()
    try:
        secrets = st.secrets
        for key in _SECRET_KEYS:
            if key in secrets and not os.environ.get(key):
                value = secrets.get(key)
                if value is not None:
                    os.environ[key] = str(value).strip()
    except Exception:
        return


def init_state() -> None:
    defaults = {
        "docs": {},
        "doc_order": [],
        "active_doc_id": None,
        "processed_uploads": set(),
        "uploader_key": 0,
        "library_result": None,
        "library_chat_history": [],
        "library_query_cache": None,
        "chat_scope": "document",
        "chat_open": False,
        "summary_length": "medium",
        "summary_scope": "document",
        "selected_pages": [1],
        "open_doc_info": set(),
        "preview_page": 1,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def documents() -> List[Dict]:
    docs = st.session_state["docs"]
    return [docs[doc_id] for doc_id in st.session_state["doc_order"] if doc_id in docs]


def active_document() -> Optional[Dict]:
    doc_id = st.session_state.get("active_doc_id")
    docs = st.session_state["docs"]
    if doc_id and doc_id in docs:
        return docs[doc_id]
    order = st.session_state["doc_order"]
    if order and order[0] in docs:
        st.session_state["active_doc_id"] = order[0]
        return docs[order[0]]
    return None


def _upload_signature(filename: str, data: bytes) -> str:
    digest = hashlib.sha256(data[:4096]).hexdigest()[:12]
    return f"{filename}:{len(data)}:{digest}"


def ingest_uploads(uploaded_files) -> None:
    if not uploaded_files:
        return
    docs = st.session_state["docs"]
    order = st.session_state["doc_order"]
    processed = st.session_state["processed_uploads"]
    added = 0
    errors: List[str] = []

    for uploaded in uploaded_files:
        data = uploaded.getvalue()
        sig = _upload_signature(uploaded.name, data)
        if sig in processed:
            continue
        if len(order) >= MAX_FILES:
            errors.append(f"{uploaded.name}: limit of {MAX_FILES} PDFs reached.")
            processed.add(sig)
            continue
        try:
            validate_upload(uploaded.name, data)
            page_count, pages = extract_document(data)
        except PdfError as exc:
            errors.append(f"{uploaded.name}: {exc.message}")
            processed.add(sig)
            continue
        except Exception:
            errors.append(f"{uploaded.name}: could not read this PDF.")
            processed.add(sig)
            continue

        doc_id = uuid.uuid4().hex
        docs[doc_id] = {
            "id": doc_id,
            "uploadSig": sig,
            "filename": uploaded.name,
            "bytes": data,
            "sizeBytes": len(data),
            "sizeLabel": human_size(len(data)),
            "pageCount": page_count,
            "pages": pages,
            "totalWords": sum(page["wordCount"] for page in pages),
            "lastResult": None,
            "index": None,
            "ragStatus": "pending",
            "ragError": None,
            "queryCache": None,
            "chatHistory": [],
        }
        order.append(doc_id)
        processed.add(sig)
        if not st.session_state.get("active_doc_id"):
            st.session_state["active_doc_id"] = doc_id
            st.session_state["preview_page"] = 1
        added += 1

    if added:
        st.session_state["library_query_cache"] = None
    for message in errors:
        st.error(message)


def remove_document(doc_id: str) -> None:
    removed = st.session_state["docs"].pop(doc_id, None)
    if removed and removed.get("uploadSig"):
        st.session_state["processed_uploads"].discard(removed["uploadSig"])
    st.session_state["doc_order"] = [item for item in st.session_state["doc_order"] if item != doc_id]
    st.session_state["open_doc_info"].discard(doc_id)
    st.session_state["library_query_cache"] = None
    if st.session_state.get("active_doc_id") == doc_id:
        order = st.session_state["doc_order"]
        st.session_state["active_doc_id"] = order[0] if order else None
        st.session_state["preview_page"] = 1
        st.session_state["selected_pages"] = [1]
    if not st.session_state["doc_order"]:
        st.session_state["library_result"] = None
        st.session_state["library_chat_history"] = []
        st.session_state["processed_uploads"] = set()
        st.session_state["chat_open"] = False
        st.session_state["uploader_key"] += 1


def clear_all_documents() -> None:
    st.session_state["docs"] = {}
    st.session_state["doc_order"] = []
    st.session_state["active_doc_id"] = None
    st.session_state["open_doc_info"] = set()
    st.session_state["processed_uploads"] = set()
    st.session_state["uploader_key"] += 1
    st.session_state["library_result"] = None
    st.session_state["library_chat_history"] = []
    st.session_state["library_query_cache"] = None
    st.session_state["chat_open"] = False
    st.session_state["preview_page"] = 1
    st.session_state["selected_pages"] = [1]


def ensure_doc_index(doc: Dict) -> bool:
    if doc.get("ragStatus") == "ready" and doc.get("index"):
        return True
    try:
        index = build_index(doc["pages"])
    except RagError as exc:
        doc["ragStatus"] = "error"
        doc["ragError"] = exc.message
        return False
    except Exception:
        doc["ragStatus"] = "error"
        doc["ragError"] = "Could not prepare this PDF for questions."
        return False
    doc["index"] = index
    doc["ragStatus"] = "ready"
    doc["ragError"] = None
    doc["queryCache"] = None
    return True


def session_query_cache(current: Optional[Dict], index: Dict) -> Dict:
    c_model = chat_model()
    e_model = embed_model()
    expected = cache_identity(index, c_model, e_model)
    if isinstance(current, dict) and all(current.get(k) == expected[k] for k in expected):
        return current
    return empty_query_cache(index, c_model, e_model)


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
