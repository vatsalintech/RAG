"""Per-document answer/retrieval cache and shared embedding cache."""

from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Dict, List, Optional, Sequence

from storage import _atomic_write_text, document_dir, store_dir


SEMANTIC_ANSWER_THRESHOLD = 0.92
SEMANTIC_RETRIEVAL_THRESHOLD = 0.90
MAX_QUERY_CACHE_ENTRIES = 40
MAX_EMBEDDING_CACHE_ENTRIES = 400

_EMBEDDING_MEMORY: Dict[str, List[float]] = {}


def normalize_question(question: str) -> str:
    return re.sub(r"\s+", " ", (question or "").strip().lower())


def index_content_hash(index: Dict) -> str:
    digest = hashlib.sha256()
    for chunk in index.get("chunks") or []:
        doc_id = str(chunk.get("docId") or "")
        page = str(chunk.get("page") if chunk.get("page") is not None else "")
        text = str(chunk.get("text") or "")
        if doc_id:
            digest.update(doc_id.encode("utf-8"))
            digest.update(b"\x1e")
        digest.update(page.encode("utf-8"))
        digest.update(b"\x00")
        digest.update(text.encode("utf-8"))
        digest.update(b"\x1f")
    return digest.hexdigest()[:16]


def cache_identity(index: Dict, chat_model: str, embed_model: str) -> Dict:
    return {
        "embedModel": embed_model,
        "chatModel": chat_model,
        "chunkCount": int(index.get("chunkCount") or len(index.get("chunks") or [])),
        "indexHash": index_content_hash(index),
    }


def empty_query_cache(index: Dict, chat_model: str, embed_model: str) -> Dict:
    return {
        **cache_identity(index, chat_model, embed_model),
        "entries": [],
    }


def query_cache_path(doc_id: str):
    return document_dir(doc_id) / "cache.json"


def library_query_cache_path():
    return store_dir() / "library-cache.json"


def _load_cache_from_path(path, index: Dict, chat_model: str, embed_model: str) -> Dict:
    expected = cache_identity(index, chat_model, embed_model)
    if not path.is_file():
        return empty_query_cache(index, chat_model, embed_model)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_query_cache(index, chat_model, embed_model)
    if not isinstance(data, dict):
        return empty_query_cache(index, chat_model, embed_model)
    if any(data.get(key) != expected[key] for key in expected):
        return empty_query_cache(index, chat_model, embed_model)
    entries = data.get("entries")
    if not isinstance(entries, list):
        entries = []
    return {**expected, "entries": entries}


def load_query_cache(doc_id: str, index: Dict, chat_model: str, embed_model: str) -> Dict:
    return _load_cache_from_path(query_cache_path(doc_id), index, chat_model, embed_model)


def save_query_cache(doc_id: str, cache: Dict) -> None:
    folder = document_dir(doc_id)
    folder.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(query_cache_path(doc_id), json.dumps(cache, ensure_ascii=True))


def invalidate_query_cache(doc_id: str) -> None:
    path = query_cache_path(doc_id)
    if path.is_file():
        path.unlink(missing_ok=True)


def load_library_query_cache(index: Dict, chat_model: str, embed_model: str) -> Dict:
    return _load_cache_from_path(library_query_cache_path(), index, chat_model, embed_model)


def save_library_query_cache(cache: Dict) -> None:
    path = library_query_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(path, json.dumps(cache, ensure_ascii=True))


def invalidate_library_query_cache() -> None:
    path = library_query_cache_path()
    if path.is_file():
        path.unlink(missing_ok=True)


def _best_entry(
    cache: Dict,
    question: str,
    query_embedding: Optional[Sequence[float]],
    threshold: float,
    cosine_similarity,
    context: str = "",
) -> Optional[Dict]:
    normalized = normalize_question(question)
    expected_context = context or ""
    entries = cache.get("entries") or []
    for entry in entries:
        if (entry.get("context") or "") != expected_context:
            continue
        if entry.get("normalized") == normalized:
            return entry
    if not query_embedding:
        return None
    best = None
    best_score = threshold
    for entry in entries:
        if (entry.get("context") or "") != expected_context:
            continue
        embedding = entry.get("embedding") or []
        score = cosine_similarity(query_embedding, embedding)
        if score >= best_score:
            best = entry
            best_score = score
    return best


def lookup_cached_answer(
    cache: Dict,
    question: str,
    query_embedding: Optional[Sequence[float]],
    cosine_similarity,
    context: str = "",
) -> Optional[Dict]:
    entry = _best_entry(
        cache,
        question,
        query_embedding,
        SEMANTIC_ANSWER_THRESHOLD,
        cosine_similarity,
        context=context,
    )
    if not entry or not entry.get("result"):
        return None
    hit = "exact" if entry.get("normalized") == normalize_question(question) else "semantic"
    return {"hit": hit, "result": dict(entry["result"]), "chunks": list(entry.get("chunks") or [])}


def lookup_cached_retrieval(
    cache: Dict,
    question: str,
    query_embedding: Optional[Sequence[float]],
    cosine_similarity,
    context: str = "",
) -> Optional[List[Dict]]:
    entry = _best_entry(
        cache,
        question,
        query_embedding,
        SEMANTIC_RETRIEVAL_THRESHOLD,
        cosine_similarity,
        context=context,
    )
    chunks = (entry or {}).get("chunks") or []
    return [dict(chunk) for chunk in chunks] if chunks else None


def store_query_cache_entry(
    cache: Dict,
    question: str,
    embedding: Sequence[float],
    result: Dict,
    chunks: Sequence[Dict],
    context: str = "",
) -> Dict:
    normalized = normalize_question(question)
    expected_context = context or ""
    entries = [
        entry
        for entry in cache.get("entries") or []
        if not (
            entry.get("normalized") == normalized
            and (entry.get("context") or "") == expected_context
        )
    ]
    entries.append(
        {
            "question": question,
            "normalized": normalized,
            "context": expected_context,
            "embedding": [float(value) for value in embedding],
            "result": {
                "answer": result.get("answer"),
                "pages": list(result.get("pages") or []),
                "sources": list(result.get("sources") or []),
                "citations": list(result.get("citations") or []),
                "confidence": result.get("confidence"),
                "abstained": result.get("abstained"),
                "verification": result.get("verification"),
                "contradictions": list(result.get("contradictions") or []),
                "grounded": result.get("grounded"),
                "security": result.get("security"),
            },
            "chunks": [
                {
                    "page": chunk.get("page"),
                    "text": chunk.get("text"),
                    "score": chunk.get("score"),
                }
                for chunk in chunks
            ],
        }
    )
    cache["entries"] = entries[-MAX_QUERY_CACHE_ENTRIES:]
    return cache


def embedding_cache_path():
    return store_dir() / ".embedding-cache.json"


def embedding_cache_key(model: str, task_type: str, text: str) -> str:
    raw = f"{model}|{task_type}|{text}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _load_embedding_disk_cache() -> Dict[str, List[float]]:
    path = embedding_cache_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    cleaned = {}
    for key, value in data.items():
        if isinstance(value, list) and value:
            cleaned[str(key)] = [float(item) for item in value]
    return cleaned


def _save_embedding_disk_cache() -> None:
    items = list(_EMBEDDING_MEMORY.items())[-MAX_EMBEDDING_CACHE_ENTRIES:]
    _EMBEDDING_MEMORY.clear()
    _EMBEDDING_MEMORY.update(items)
    store_dir().mkdir(parents=True, exist_ok=True)
    _atomic_write_text(
        embedding_cache_path(),
        json.dumps(_EMBEDDING_MEMORY, ensure_ascii=True),
    )


def get_cached_embedding(model: str, task_type: str, text: str) -> Optional[List[float]]:
    key = embedding_cache_key(model, task_type, text)
    if key in _EMBEDDING_MEMORY:
        return list(_EMBEDDING_MEMORY[key])
    disk = _load_embedding_disk_cache()
    if disk:
        _EMBEDDING_MEMORY.update(disk)
    vector = _EMBEDDING_MEMORY.get(key)
    return list(vector) if vector else None


def store_cached_embedding(
    model: str,
    task_type: str,
    text: str,
    vector: Sequence[float],
    *,
    persist: bool = True,
) -> None:
    key = embedding_cache_key(model, task_type, text)
    _EMBEDDING_MEMORY[key] = [float(value) for value in vector]
    if persist:
        _save_embedding_disk_cache()


def flush_embedding_cache() -> None:
    if _EMBEDDING_MEMORY:
        _save_embedding_disk_cache()


def clear_embedding_memory() -> None:
    _EMBEDDING_MEMORY.clear()
