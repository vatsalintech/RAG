"""Chunking, vector similarity, and multi-document index helpers for RAG."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

from gemini_client import embed_model as _embed_model


CHUNK_CHARS = 900
CHUNK_OVERLAP = 160
TOP_K = 4
LIBRARY_TOP_K = 6
EMBED_BATCH_SIZE = 8


def chunk_pages(pages: Sequence[Dict]) -> List[Dict]:
    chunks: List[Dict] = []
    for page in pages:
        text = (page.get("text") or "").strip()
        if not text:
            continue
        start = 0
        while start < len(text):
            end = min(len(text), start + CHUNK_CHARS)
            if end < len(text):
                split_at = max(text.rfind(". ", start, end), text.rfind("\n", start, end))
                if split_at > start + 200:
                    end = split_at + 1
            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    {
                        "id": len(chunks),
                        "page": page["page"],
                        "text": piece,
                    }
                )
            if end >= len(text):
                break
            start = max(end - CHUNK_OVERLAP, start + 1)
    return chunks


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


def source_meta(chunk: Dict) -> Dict:
    meta = {}
    if chunk.get("docId"):
        meta["docId"] = chunk["docId"]
    if chunk.get("filename"):
        meta["filename"] = chunk["filename"]
    return meta


def pages_text(pages: Optional[Sequence[Dict]]) -> str:
    return "\n".join(str(page.get("text") or "") for page in pages or [])


def combine_indices(documents: Sequence[Dict]) -> Dict:
    combined: List[Dict] = []
    filenames: List[str] = []
    embed_models: List[str] = []
    for document in documents:
        index = document.get("index") or {}
        chunks = index.get("chunks") or []
        if not chunks:
            continue
        doc_id = document.get("id")
        filename = document.get("filename") or "Untitled PDF"
        if filename not in filenames:
            filenames.append(filename)
        model = index.get("embedModel")
        if model and model not in embed_models:
            embed_models.append(model)
        for chunk in chunks:
            combined.append(
                {
                    **chunk,
                    "docId": doc_id,
                    "filename": filename,
                }
            )
    return {
        "embedModel": embed_models[0] if embed_models else _embed_model(),
        "chunkCount": len(combined),
        "documentCount": len(filenames),
        "filenames": filenames,
        "chunks": combined,
    }
