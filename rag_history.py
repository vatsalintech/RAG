"""Conversation history normalization and follow-up detection for RAG Q&A."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence


HISTORY_TURNS = 6
FOLLOWUP_RE = re.compile(
    r"\b("
    r"it|that|this|those|these|they|them|he|she|his|her|their|"
    r"the (?:first|second|third|last|other|same|next)(?: one| point| item| finding)?|"
    r"what about|how about|and then|why so|the other"
    r")\b",
    re.I,
)


def normalize_history(history: Optional[Sequence[Dict]]) -> List[Dict]:
    cleaned = []
    for item in history or []:
        role = str(item.get("role") or "").strip().lower()
        text = str(item.get("text") or "").strip()
        if role in {"user", "assistant"} and text:
            cleaned.append({"role": role, "text": text[:1000]})
    return cleaned[-HISTORY_TURNS:]


def format_history(history: Optional[Sequence[Dict]]) -> str:
    lines = []
    for item in normalize_history(history):
        lines.append(f"{item['role']}: {item['text']}")
    return "\n".join(lines)


def history_fingerprint(history: Optional[Sequence[Dict]]) -> str:
    return format_history(history).lower()


def looks_like_followup(question: str, history: Optional[Sequence[Dict]]) -> bool:
    if not normalize_history(history):
        return False
    text = (question or "").strip()
    if not text:
        return False
    if FOLLOWUP_RE.search(text):
        return True
    return len(text.split()) <= 7


def local_followup_rewrite(question: str, history: Optional[Sequence[Dict]]) -> str:
    turns = normalize_history(history)
    last_user = next((item["text"] for item in reversed(turns) if item["role"] == "user"), "")
    last_answer = next((item["text"] for item in reversed(turns) if item["role"] == "assistant"), "")
    parts = [question]
    if last_user:
        parts.append(f"Previous question: {last_user}")
    if last_answer:
        parts.append(f"Previous answer: {last_answer}")
    return " ".join(parts)
