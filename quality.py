"""Answer-quality checks for grounded PDF questions."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence


ABSTAIN_MESSAGE = "I don't have enough information in this PDF to answer that."
LOW_SCORE = 0.35
MEDIUM_SCORE = 0.50
HIGH_SCORE = 0.68

NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")
CLAIM_RE = re.compile(
    r"\b([A-Za-z]{3,})\s+(\d+(?:\.\d+)?%?)\s+([A-Za-z]{3,})\b"
)
YEAR_RE = re.compile(r"^(?:18|19|20)\d{2}$")
PAGE_REF_RE = re.compile(r"(?:page|pages|p\.)\s*$", re.I)
SENTENCE_RE = re.compile(r"[^.!?\n]+(?:[.!?]|$)")
WORD_RE = re.compile(r"[A-Za-z]{4,}")
ABSTAIN_MARKERS = (
    "i don't have enough information",
    "i could not find",
    "not enough information",
    "not found in the document",
    "cannot answer",
)
CITATION_LIMIT = 3
QUOTE_LIMIT = 220


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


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


def _is_incidental_number(answer: str, match: re.Match) -> bool:
    value = match.group(0)
    if YEAR_RE.match(value.rstrip("%")):
        return True
    prefix = (answer or "")[max(0, match.start() - 8) : match.start()]
    return bool(PAGE_REF_RE.search(prefix))


def extract_claims(answer: str) -> List[str]:
    claims = []
    for match in NUMBER_RE.finditer(answer or ""):
        value = match.group(0)
        if _is_incidental_number(answer, match):
            continue
        if value not in claims:
            claims.append(value)
    return claims


def verify_claims(answer: str, chunks: Sequence[Dict], document_text: str = "") -> Dict:
    context = document_text or _context_text(chunks)
    supported = []
    unsupported = []
    for claim in extract_claims(answer):
        if claim in context or (
            claim.endswith("%") and claim[:-1] in context
        ):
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
        filename = chunk.get("filename")
        for prev, number, noun in CLAIM_RE.findall(text):
            key = (prev.lower(), noun.lower())
            current = {
                "page": chunk.get("page"),
                "filename": filename,
                "value": number,
                "phrase": f"{prev} {number} {noun}",
            }
            previous = seen.get(key)
            if previous and previous["value"] != number:
                prev_loc = (
                    f"{previous['filename']} page {previous['page']}"
                    if previous.get("filename")
                    else f"Page {previous['page']}"
                )
                curr_loc = (
                    f"{current['filename']} page {current['page']}"
                    if current.get("filename")
                    else f"page {current['page']}"
                )
                conflicts.append(
                    {
                        "pages": sorted({previous["page"], current["page"]}),
                        "detail": (
                            f"{prev_loc} says '{previous['phrase']}', "
                            f"but {curr_loc} says '{current['phrase']}'."
                        ),
                    }
                )
            else:
                seen[key] = current
    return conflicts


def _quote_in_chunks(quote: str, chunks: Sequence[Dict]) -> Optional[Dict]:
    needle = _normalize(quote)
    if len(needle) < 12:
        return None
    for chunk in chunks:
        if needle in _normalize(str(chunk.get("text") or "")):
            return chunk
    return None


def _answer_terms(answer: str) -> List[str]:
    terms = extract_claims(answer)
    for word in WORD_RE.findall(answer or ""):
        lowered = word.lower()
        if lowered not in terms:
            terms.append(lowered)
    return terms


def _snippet_for_answer(text: str, answer: str) -> str:
    sentences = [part.strip() for part in SENTENCE_RE.findall(text or "") if part.strip()]
    terms = _answer_terms(answer)
    best = ""
    best_score = 0
    for sentence in sentences:
        lowered = sentence.lower()
        score = 0
        for term in terms:
            if term.lower() in lowered:
                score += 3 if any(char.isdigit() for char in term) else 1
        if score > best_score:
            best = sentence
            best_score = score
    snippet = best if best_score else (text or "")
    return snippet[:QUOTE_LIMIT].strip()


def _citation_supports_answer(quote: str, answer: str) -> bool:
    if looks_like_abstention(answer):
        return False
    quote_norm = _normalize(quote)
    answer_norm = _normalize(answer)
    if not quote_norm or not answer_norm:
        return False
    for claim in extract_claims(answer):
        if claim.lower() in quote_norm:
            return True
    answer_words = set(WORD_RE.findall(answer_norm))
    quote_words = set(WORD_RE.findall(quote_norm))
    return len(answer_words & quote_words) >= 2 or (
        bool(answer_words) and answer_words <= quote_words
    )


def _chunk_source_fields(chunk: Dict) -> Dict:
    extra = {}
    if chunk.get("docId"):
        extra["docId"] = chunk["docId"]
    if chunk.get("filename"):
        extra["filename"] = chunk["filename"]
    return extra


def build_citations(
    chunks: Sequence[Dict],
    pages: Sequence[int] | None = None,
    answer: str = "",
    model_citations: Optional[Sequence[Dict]] = None,
) -> List[Dict]:
    citations: List[Dict] = []
    seen = set()
    doc_ids = {chunk.get("docId") or chunk.get("filename") for chunk in chunks if chunk.get("docId") or chunk.get("filename")}
    multi_doc = len(doc_ids) > 1

    for item in model_citations or []:
        quote = str(item.get("quote") or "").strip()
        chunk = _quote_in_chunks(quote, chunks)
        if not chunk or not _citation_supports_answer(quote, answer):
            continue
        page = item.get("page") if item.get("page") is not None else chunk.get("page")
        source_fields = _chunk_source_fields(chunk)
        key = (source_fields.get("docId") or source_fields.get("filename") or "", page, _normalize(quote)[:80])
        if key in seen:
            continue
        seen.add(key)
        citations.append({"page": page, "quote": quote[:QUOTE_LIMIT], **source_fields})
        if len(citations) >= CITATION_LIMIT:
            return citations

    wanted = set(pages or [])
    ranked = []
    for chunk in chunks:
        page = chunk.get("page")
        if wanted and not multi_doc and page not in wanted:
            continue
        snippet = _snippet_for_answer(str(chunk.get("text") or ""), answer)
        if not snippet or not _citation_supports_answer(snippet, answer):
            continue
        source_fields = _chunk_source_fields(chunk)
        ranked.append(
            {
                "page": page,
                "quote": snippet,
                "score": float(chunk.get("score") or 0.0),
                **source_fields,
            }
        )
    ranked.sort(key=lambda item: item["score"], reverse=True)
    for item in ranked:
        source_fields = _chunk_source_fields(item)
        key = (source_fields.get("docId") or source_fields.get("filename") or "", item["page"], _normalize(item["quote"])[:80])
        if key in seen:
            continue
        seen.add(key)
        citations.append({"page": item["page"], "quote": item["quote"], **source_fields})
        if len(citations) >= CITATION_LIMIT:
            break
    return citations


def apply_answer_quality(
    result: Dict,
    chunks: Sequence[Dict],
    document_text: str = "",
) -> Dict:
    checked = dict(result)
    answer = str(checked.get("answer") or "").strip()
    confidence = retrieval_confidence(chunks)
    contradictions = find_contradictions(chunks)
    citations = build_citations(
        chunks,
        checked.get("pages") or [],
        answer=answer,
        model_citations=checked.get("citations") or [],
    )
    verification = verify_claims(answer, chunks, document_text=document_text)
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
