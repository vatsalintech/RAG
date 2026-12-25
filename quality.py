"""Answer-quality checks for grounded PDF questions."""

from __future__ import annotations

import re
from typing import Dict, List, Sequence


ABSTAIN_MESSAGE = "I don't have enough information in this PDF to answer that."
LOW_SCORE = 0.35
MEDIUM_SCORE = 0.50
HIGH_SCORE = 0.68

NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")
CLAIM_RE = re.compile(
    r"\b([A-Za-z]{3,})\s+(\d+(?:\.\d+)?%?)\s+([A-Za-z]{3,})\b"
)
ABSTAIN_MARKERS = (
    "i don't have enough information",
    "i could not find",
    "not enough information",
    "not found in the document",
    "cannot answer",
)


def _context_text(chunks: Sequence[Dict]) -> str:
    return "\n".join(str(chunk.get("text") or "") for chunk in chunks)


def retrieval_confidence(chunks: Sequence[Dict]) -> Dict:
    scores = [float(chunk.get("score") or 0.0) for chunk in chunks]
    best = max(scores) if scores else 0.0
    average = (sum(scores) / len(scores)) if scores else 0.0
    if best >= HIGH_SCORE:
        label = "high"
    elif best >= MEDIUM_SCORE:
        label = "medium"
    else:
        label = "low"
    return {
        "label": label,
        "score": round(best, 4),
        "average": round(average, 4),
        "sufficient": best >= LOW_SCORE,
    }


def looks_like_abstention(answer: str) -> bool:
    lowered = (answer or "").strip().lower()
    return any(marker in lowered for marker in ABSTAIN_MARKERS)


def extract_claims(answer: str) -> List[str]:
    claims = []
    for match in NUMBER_RE.findall(answer or ""):
        if match not in claims:
            claims.append(match)
    return claims


def verify_claims(answer: str, chunks: Sequence[Dict]) -> Dict:
    context = _context_text(chunks)
    supported = []
    unsupported = []
    for claim in extract_claims(answer):
        if claim in context:
            supported.append(claim)
        else:
            unsupported.append(claim)
    return {
        "supported": supported,
        "unsupported": unsupported,
        "ok": not unsupported,
    }


def find_contradictions(chunks: Sequence[Dict]) -> List[Dict]:
    seen: Dict[tuple, Dict] = {}
    conflicts = []
    for chunk in chunks:
        text = str(chunk.get("text") or "")
        for prev, number, noun in CLAIM_RE.findall(text):
            key = (prev.lower(), noun.lower())
            current = {
                "page": chunk.get("page"),
                "value": number,
                "phrase": f"{prev} {number} {noun}",
            }
            previous = seen.get(key)
            if previous and previous["value"] != number:
                conflicts.append(
                    {
                        "pages": sorted({previous["page"], current["page"]}),
                        "detail": (
                            f"Page {previous['page']} says '{previous['phrase']}', "
                            f"but page {current['page']} says '{current['phrase']}'."
                        ),
                    }
                )
            else:
                seen[key] = current
    return conflicts


def build_citations(chunks: Sequence[Dict], pages: Sequence[int] | None = None) -> List[Dict]:
    wanted = set(pages or [])
    citations = []
    for chunk in chunks:
        page = chunk.get("page")
        if wanted and page not in wanted:
            continue
        snippet = str(chunk.get("text") or "").strip()
        if not snippet:
            continue
        citations.append(
            {
                "page": page,
                "quote": snippet[:220].strip(),
            }
        )
    if not citations:
        for chunk in chunks:
            snippet = str(chunk.get("text") or "").strip()
            if snippet:
                citations.append({"page": chunk.get("page"), "quote": snippet[:220].strip()})
    return citations


def apply_answer_quality(result: Dict, chunks: Sequence[Dict]) -> Dict:
    checked = dict(result)
    answer = str(checked.get("answer") or "").strip()
    confidence = retrieval_confidence(chunks)
    contradictions = find_contradictions(chunks)
    citations = build_citations(chunks, checked.get("pages") or [])
    verification = verify_claims(answer, chunks)
    abstained = looks_like_abstention(answer)

    if not confidence["sufficient"] or (verification["unsupported"] and not abstained):
        checked["answer"] = ABSTAIN_MESSAGE
        checked["pages"] = []
        citations = []
        abstained = True
        verification = {"supported": [], "unsupported": verification["unsupported"], "ok": False}

    if abstained and not looks_like_abstention(checked["answer"]):
        checked["answer"] = ABSTAIN_MESSAGE
    if abstained:
        checked["answer"] = ABSTAIN_MESSAGE
        checked["pages"] = []
        citations = []

    checked["citations"] = citations
    checked["confidence"] = confidence
    checked["abstained"] = abstained
    checked["verification"] = verification
    checked["contradictions"] = contradictions
    checked["grounded"] = (not abstained) and verification["ok"] and confidence["sufficient"]
    if not checked.get("pages") and citations:
        checked["pages"] = [item["page"] for item in citations if item.get("page") is not None]
    return checked
