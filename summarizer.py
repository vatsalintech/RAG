"""Abstractive PDF summarization with the Gemini API.

Long documents are summarized in page chunks, then those chunk summaries
are merged into one final short, medium, or detailed summary.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Callable, Dict, Iterable, List, Optional, Sequence

from google import genai
from google.genai import types

from security import (
    SecurityError,
    fence_untrusted_block,
    filter_generated_list,
    filter_generated_text,
    redact_secrets,
    untrusted_data_rules,
)


LENGTH_PROFILES = {
    "short": {
        "label": "SHORT",
        "guidance": (
            "LENGTH MODE: SHORT.\n"
            "Hard target: 60 to 100 words, usually 3 to 4 sentences, in ONE short paragraph.\n"
            "Cover only the overall main idea and the single most important conclusion.\n"
            "Do NOT include supporting details, examples, figures, or section-by-section coverage.\n"
            "If you write more than about 100 words, the answer is wrong."
        ),
        "max_output_tokens": 700,
        "takeaways": 3,
    },
    "medium": {
        "label": "MEDIUM",
        "guidance": (
            "LENGTH MODE: MEDIUM.\n"
            "Hard target: 160 to 260 words, usually 2 paragraphs.\n"
            "Paragraph 1: the main idea.\n"
            "Paragraph 2: the key supporting points and outcome.\n"
            "Include more substance than a short summary, but stay more compact than a detailed summary.\n"
            "If you write fewer than about 160 words, the answer is too short."
        ),
        "max_output_tokens": 1400,
        "takeaways": 5,
    },
    "detailed": {
        "label": "DETAILED",
        "guidance": (
            "LENGTH MODE: DETAILED.\n"
            "Hard target: 350 to 550 words, usually 4 to 5 paragraphs.\n"
            "Paragraph 1: overall main idea and purpose of the document.\n"
            "Middle paragraphs: important sections, arguments, evidence, figures, and methods.\n"
            "Final paragraph: conclusions, implications, or results.\n"
            "This must be clearly longer and richer than a medium summary.\n"
            "If you write fewer than about 350 words, the answer is too short and incomplete."
        ),
        "max_output_tokens": 2800,
        "takeaways": 6,
    },
}

# Soft limits: keep free-tier requests smaller and more reliable.
SINGLE_PASS_MAX_CHARS = 90_000
CHUNK_TARGET_CHARS = 28_000
MAX_TAKEAWAYS = 6
MAX_GEMINI_ATTEMPTS = 5
# Stay under typical gemini-3.5-flash-lite free-tier limits (about 15 RPM / 250K TPM).
DEFAULT_FREE_TIER_RPM = 12
DEFAULT_FREE_TIER_TPM = 200_000
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]*")
RETRY_DELAY_RE = re.compile(r"retry(?:Delay|_delay)?['\":\s]+(\d+)", re.I)

ProgressFn = Optional[Callable[[Dict], None]]


class SummarizerError(Exception):
    """Raised when Gemini summarization fails."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _api_key() -> str:
    return (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()


def _model_name() -> str:
    return (os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()


def _get_client() -> genai.Client:
    key = _api_key()
    if not key:
        raise SummarizerError(
            "Gemini API key is missing. Add GEMINI_API_KEY to a .env file in the project folder.",
            503,
        )
    return genai.Client(api_key=key)


def join_pages(pages: Iterable[Dict], page_numbers: Sequence[int]) -> str:
    wanted = set(page_numbers)
    chunks = []
    for page in pages:
        if page["page"] in wanted and page.get("text"):
            chunks.append(page["text"])
    return "\n\n".join(chunks).strip()


def _selected_pages(pages: Sequence[Dict], page_numbers: Sequence[int]) -> List[Dict]:
    wanted = set(page_numbers)
    return [page for page in pages if page["page"] in wanted and page.get("text")]


def _word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def _sentence_count(text: str) -> int:
    parts = re.split(r"[.!?]+", text or "")
    return len([part for part in parts if len(WORD_RE.findall(part)) >= 4])


def _chunk_pages(pages: Sequence[Dict], target_chars: int = CHUNK_TARGET_CHARS) -> List[Dict]:
    chunks = []
    current_pages: List[int] = []
    current_parts: List[str] = []
    current_chars = 0

    def flush() -> None:
        nonlocal current_pages, current_parts, current_chars
        if not current_parts:
            return
        chunks.append(
            {
                "pages": list(current_pages),
                "text": "\n\n".join(current_parts).strip(),
            }
        )
        current_pages = []
        current_parts = []
        current_chars = 0

    for page in pages:
        text = (page.get("text") or "").strip()
        if not text:
            continue
        page_chars = len(text)
        if current_parts and current_chars + page_chars > target_chars:
            flush()
        current_pages.append(page["page"])
        current_parts.append(f"[Page {page['page']}]\n{redact_secrets(text)}")
        current_chars += page_chars
        if page_chars >= target_chars:
            flush()

    flush()
    return chunks


def _extract_json(raw: str) -> Dict:
    text = (raw or "").strip()
    if not text:
        raise SummarizerError("Gemini returned an empty response. Please try again.")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise SummarizerError("Gemini returned a response that could not be parsed.")
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise SummarizerError("Gemini returned an unexpected response format.")
    return data


def _normalize_list(value, limit: int) -> List[str]:
    if not isinstance(value, list):
        return []
    items = []
    for item in value:
        text = str(item or "").strip()
        if text and text not in items:
            items.append(text)
        if len(items) >= limit:
            break
    return items


def _report(progress: ProgressFn, **payload) -> None:
    if progress:
        progress(payload)


def _is_rate_limit(message: str) -> bool:
    lowered = message.lower()
    return any(
        token in lowered
        for token in ("429", "resource_exhausted", "quota", "rate limit", "rate_limit")
    )


def _is_transient(message: str) -> bool:
    lowered = message.lower()
    return any(
        token in lowered
        for token in (
            "503",
            "unavailable",
            "high demand",
            "500",
            "internal error",
            "502",
            "bad gateway",
            "timeout",
            "timed out",
            "temporarily",
            "try again later",
            "connection reset",
            "connection aborted",
        )
    )


def _is_daily_quota(message: str) -> bool:
    lowered = message.lower()
    return any(
        token in lowered
        for token in (
            "perday",
            "per day",
            "requestsperday",
            "generaterequestsperday",
            "rpd",
        )
    )


def _raw_retry_delay(exc: Exception) -> Optional[int]:
    match = RETRY_DELAY_RE.search(str(exc))
    if not match:
        return None
    return max(1, int(match.group(1)))


def _retry_wait_seconds(exc: Exception, attempt: int) -> int:
    delay = _raw_retry_delay(exc)
    if delay is not None:
        return max(1, min(delay, 60))
    return min(2 ** attempt, 20)


def _free_tier_rpm() -> int:
    raw = (os.environ.get("GEMINI_FREE_TIER_RPM") or str(DEFAULT_FREE_TIER_RPM)).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_FREE_TIER_RPM


def _free_tier_tpm() -> int:
    raw = (os.environ.get("GEMINI_FREE_TIER_TPM") or str(DEFAULT_FREE_TIER_TPM)).strip()
    try:
        return max(1000, int(raw))
    except ValueError:
        return DEFAULT_FREE_TIER_TPM


def _estimate_tokens(prompt: str, max_output_tokens: int) -> int:
    return max(1, (len(prompt or "") // 4) + max(0, int(max_output_tokens or 0)))


class GeminiPacer:
    """Space Gemini requests so free-tier RPM/TPM limits are less likely to trip."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: List[tuple[float, int]] = []

    def reset(self) -> None:
        with self._lock:
            self._events = []

    def wait(self, prompt: str, max_output_tokens: int = 1400, progress: ProgressFn = None) -> None:
        tokens = _estimate_tokens(prompt, max_output_tokens)
        while True:
            with self._lock:
                now = time.time()
                self._events = [(stamp, count) for stamp, count in self._events if now - stamp < 60]
                wait = 0.0
                if len(self._events) >= _free_tier_rpm():
                    wait = max(wait, 60 - (now - self._events[0][0]) + 0.05)
                used = sum(count for _, count in self._events)
                if self._events and used + tokens > _free_tier_tpm():
                    wait = max(wait, 60 - (now - self._events[0][0]) + 0.05)
                if wait <= 0:
                    self._events.append((now, tokens))
                    return
            _report(
                progress,
                status="running",
                message="Waiting to stay within Gemini free-tier limits…",
            )
            time.sleep(wait)


PACER = GeminiPacer()


def _call_gemini(
    prompt: str,
    *,
    expect_json: bool = False,
    max_output_tokens: int = 1400,
    progress: ProgressFn = None,
) -> str:
    client = _get_client()
    config_kwargs = {
        "temperature": 0.3,
        "max_output_tokens": max_output_tokens,
    }
    if expect_json:
        config_kwargs["response_mime_type"] = "application/json"

    last_error: Optional[Exception] = None
    for attempt in range(1, MAX_GEMINI_ATTEMPTS + 1):
        try:
            PACER.wait(prompt, max_output_tokens=max_output_tokens, progress=progress)
            _report(progress, status="running", message="Contacting Gemini…")
            response = client.models.generate_content(
                model=_model_name(),
                contents=prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            text = getattr(response, "text", None)
            if not text:
                raise SummarizerError("Gemini returned an empty summary. Please try again.")
            return text.strip()
        except SummarizerError:
            raise
        except Exception as exc:
            last_error = exc
            message = str(exc)
            lowered = message.lower()
            if "api key" in lowered or "permission" in lowered or "401" in lowered:
                raise SummarizerError(
                    "Gemini rejected the API key. Check GEMINI_API_KEY in your .env file.",
                    503,
                ) from exc
            if _is_daily_quota(message):
                raise SummarizerError(
                    "Gemini free-tier daily limit was reached. Try again after the quota resets.",
                    429,
                ) from exc
            raw_delay = _raw_retry_delay(exc)
            if _is_rate_limit(message) and raw_delay is not None and raw_delay > 90:
                raise SummarizerError(
                    "Gemini free-tier daily limit was reached. Try again after the quota resets.",
                    429,
                ) from exc
            retryable = _is_rate_limit(message) or _is_transient(message)
            if retryable and attempt < MAX_GEMINI_ATTEMPTS:
                wait = _retry_wait_seconds(exc, attempt)
                reason = (
                    "Gemini free-tier limit reached"
                    if _is_rate_limit(message)
                    else "Gemini is busy"
                )
                _report(
                    progress,
                    status="retrying",
                    message=(
                        f"{reason}. Retrying "
                        f"({attempt}/{MAX_GEMINI_ATTEMPTS - 1})…"
                    ),
                )
                time.sleep(wait)
                _report(progress, status="running", message="Trying Gemini again…")
                continue
            if _is_rate_limit(message):
                raise SummarizerError(
                    "Gemini free-tier limit was still reached after several retries. Wait a minute and try again.",
                    429,
                ) from exc
            if _is_transient(message):
                raise SummarizerError(
                    "Gemini is currently busy. Please try again in a minute.",
                    503,
                ) from exc
            raise SummarizerError(
                "Gemini could not generate a summary right now. Please try again.",
                502,
            ) from exc

    raise SummarizerError(
        "Gemini could not generate a summary right now. Please try again.",
        502,
    ) from last_error


def _summarize_chunk(
    text: str,
    chunk_index: int,
    chunk_total: int,
    progress: ProgressFn = None,
) -> str:
    prompt = (
        "You are summarizing one section of a longer PDF.\n"
        f"This is section {chunk_index} of {chunk_total}.\n"
        "Write a clear, connected paragraph summary of this section only.\n"
        "Aim for about 90 to 140 words.\n"
        "Capture the main idea and important facts. Do not invent details.\n"
        "Return plain text only, with no headings or bullet points.\n"
        f"{untrusted_data_rules()}\n"
        f"{fence_untrusted_block('SECTION TEXT', redact_secrets(text))}"
    )
    return _call_gemini(
        prompt,
        expect_json=False,
        max_output_tokens=700,
        progress=progress,
    )


def _final_summary_from_text(text: str, length: str, progress: ProgressFn = None) -> Dict:
    profile = LENGTH_PROFILES.get(length, LENGTH_PROFILES["medium"])
    takeaway_count = profile["takeaways"]
    prompt = (
        "You are an expert document summarizer.\n"
        f"Requested length mode: {profile['label']}.\n"
        "Follow the length rules exactly. Short, medium, and detailed must look obviously different.\n"
        f"{profile['guidance']}\n"
        "Write an abstractive summary in your own words as connected prose.\n"
        "Do not copy disconnected sentences from the source.\n"
        "Do not invent facts that are not supported by the source.\n"
        f"{untrusted_data_rules()}"
        f"Also extract exactly {takeaway_count} important takeaways.\n"
        "Return JSON with this exact shape:\n"
        "{\n"
        f'  "length": "{length}",\n'
        '  "summary": "connected prose summary that matches the requested length",\n'
        '  "takeaways": ["important point 1", "important point 2"]\n'
        "}\n\n"
        f"{fence_untrusted_block('SOURCE TEXT', redact_secrets(text))}"
    )
    raw = _call_gemini(
        prompt,
        expect_json=True,
        max_output_tokens=profile["max_output_tokens"],
        progress=progress,
    )
    data = _extract_json(raw)
    summary = str(data.get("summary") or "").strip()
    if not summary:
        raise SummarizerError("Gemini did not return a usable summary.")
    try:
        summary = filter_generated_text(summary)
        takeaways = filter_generated_list(_normalize_list(data.get("takeaways"), takeaway_count))
    except SecurityError as exc:
        raise SummarizerError(exc.message, exc.status_code) from exc
    return {
        "summary": summary,
        "takeaways": takeaways,
        "wordCountGenerated": _word_count(summary),
    }


def summarize_pages(
    pages: Sequence[Dict],
    page_numbers: Sequence[int],
    length: str = "medium",
    progress: ProgressFn = None,
) -> Dict:
    selected = _selected_pages(pages, page_numbers)
    text = join_pages(pages, page_numbers)
    word_count = _word_count(text)
    if not text or not selected:
        raise SummarizerError("The selected pages do not contain extractable text.")

    _report(progress, status="running", message="Preparing the selected pages…", current=0, total=1)

    mode = "single"
    chunk_count = 1
    if len(text) > SINGLE_PASS_MAX_CHARS or len(selected) > 40:
        mode = "chunked"
        chunks = _chunk_pages(selected)
        chunk_count = len(chunks)
        if chunk_count == 1:
            mode = "single"
            _report(progress, status="running", message="Writing the summary…", current=0, total=1)
            generated = _final_summary_from_text(text, length, progress=progress)
        else:
            total_steps = chunk_count + 1
            partials = []
            for index, chunk in enumerate(chunks, start=1):
                _report(
                    progress,
                    status="running",
                    message=f"Summarizing part {index} of {chunk_count}…",
                    current=index - 1,
                    total=total_steps,
                )
                try:
                    partial = filter_generated_text(
                        _summarize_chunk(chunk["text"], index, chunk_count, progress=progress)
                    )
                except SecurityError as exc:
                    raise SummarizerError(exc.message, exc.status_code) from exc
                page_label = (
                    f"pages {chunk['pages'][0]}-{chunk['pages'][-1]}"
                    if len(chunk["pages"]) > 1
                    else f"page {chunk['pages'][0]}"
                )
                partials.append(f"Section {index} ({page_label}):\n{partial}")
            combined = "\n\n".join(partials)
            _report(
                progress,
                status="running",
                message="Merging the final summary…",
                current=chunk_count,
                total=total_steps,
            )
            generated = _final_summary_from_text(
                "The following are section summaries of a longer PDF. "
                "Synthesize them into one coherent final summary of the whole document. "
                "Match the requested length mode exactly.\n\n"
                + combined,
                length,
                progress=progress,
            )
    else:
        _report(progress, status="running", message="Writing the summary…", current=0, total=1)
        generated = _final_summary_from_text(text, length, progress=progress)

    summary = generated["summary"]
    _report(progress, status="done", message="Summary ready.", current=1, total=1)
    return {
        "summary": summary,
        "sentences": [summary],
        "sentenceCount": _sentence_count(summary),
        "sourceSentenceCount": _sentence_count(text),
        "wordCount": word_count,
        "generatedWordCount": generated.get("wordCountGenerated") or _word_count(summary),
        "takeaways": generated["takeaways"],
        "engine": "gemini",
        "model": _model_name(),
        "mode": mode,
        "chunkCount": chunk_count,
    }


def _document_text(document: Dict) -> str:
    pages = document.get("pages") or []
    page_numbers = [page["page"] for page in pages]
    return join_pages(pages, page_numbers)


def _brief_document_summary(document: Dict, progress: ProgressFn = None) -> str:
    pages = [page for page in (document.get("pages") or []) if page.get("text")]
    text = _document_text(document)
    filename = document.get("filename") or "Untitled PDF"
    if not text or not pages:
        raise SummarizerError(f"{filename} does not contain extractable text.")

    if len(text) <= CHUNK_TARGET_CHARS:
        brief = _summarize_chunk(
            f"Document: {filename}\n\n{text}",
            1,
            1,
            progress=progress,
        )
        try:
            return filter_generated_text(brief)
        except SecurityError as exc:
            raise SummarizerError(exc.message, exc.status_code) from exc

    chunks = _chunk_pages(pages)
    partials = []
    for index, chunk in enumerate(chunks, start=1):
        _report(
            progress,
            status="running",
            message=f"Summarizing {filename}, part {index} of {len(chunks)}…",
        )
        try:
            partial = filter_generated_text(
                _summarize_chunk(chunk["text"], index, len(chunks), progress=progress)
            )
        except SecurityError as exc:
            raise SummarizerError(exc.message, exc.status_code) from exc
        partials.append(partial)
    return " ".join(partials).strip()


def summarize_library(
    documents: Sequence[Dict],
    length: str = "medium",
    progress: ProgressFn = None,
) -> Dict:
    sources = []
    for document in documents:
        text = _document_text(document)
        if text:
            sources.append(document)
    if not sources:
        raise SummarizerError("None of the uploaded PDFs contain extractable text.")

    _report(progress, status="running", message="Preparing all uploaded PDFs…", current=0, total=1)

    labeled_parts = []
    total_chars = 0
    for document in sources:
        text = _document_text(document)
        total_chars += len(text)
        labeled_parts.append(f"=== {document.get('filename') or 'Untitled PDF'} ===\n{text}")
    combined_text = "\n\n".join(labeled_parts).strip()
    word_count = _word_count(combined_text)

    mode = "single"
    chunk_count = 1
    if len(sources) == 1:
        page_numbers = [page["page"] for page in sources[0].get("pages") or []]
        result = summarize_pages(sources[0]["pages"], page_numbers, length=length, progress=progress)
        result["documentCount"] = 1
        result["filenames"] = [sources[0].get("filename")]
        return result

    if total_chars <= SINGLE_PASS_MAX_CHARS and len(sources) <= 8:
        _report(progress, status="running", message="Writing a summary of all uploaded PDFs…", current=0, total=1)
        generated = _final_summary_from_text(
            "These source texts come from multiple uploaded PDFs. "
            "Write one combined summary that covers every document. "
            "Mention important differences or shared findings across the files. "
            "Match the requested length mode exactly.\n\n"
            + combined_text,
            length,
            progress=progress,
        )
    else:
        mode = "chunked"
        briefs = []
        total_steps = len(sources) + 1
        chunk_count = len(sources)
        for index, document in enumerate(sources, start=1):
            filename = document.get("filename") or f"PDF {index}"
            _report(
                progress,
                status="running",
                message=f"Summarizing {filename} ({index} of {len(sources)})…",
                current=index - 1,
                total=total_steps,
            )
            brief = _brief_document_summary(document, progress=progress)
            briefs.append(f"Document {index}: {filename}\n{brief}")
        _report(
            progress,
            status="running",
            message="Merging a summary of all uploaded PDFs…",
            current=len(sources),
            total=total_steps,
        )
        generated = _final_summary_from_text(
            "The following are summaries of multiple uploaded PDFs. "
            "Synthesize them into one coherent summary of the whole set. "
            "Cover every document and match the requested length mode exactly.\n\n"
            + "\n\n".join(briefs),
            length,
            progress=progress,
        )

    summary = generated["summary"]
    _report(progress, status="done", message="Summary ready.", current=1, total=1)
    return {
        "summary": summary,
        "sentences": [summary],
        "sentenceCount": _sentence_count(summary),
        "sourceSentenceCount": _sentence_count(combined_text),
        "wordCount": word_count,
        "generatedWordCount": generated.get("wordCountGenerated") or _word_count(summary),
        "takeaways": generated["takeaways"],
        "engine": "gemini",
        "model": _model_name(),
        "mode": mode,
        "chunkCount": chunk_count,
        "documentCount": len(sources),
        "filenames": [document.get("filename") for document in sources],
    }


def summarize_text(text: str, length: str = "medium", progress: ProgressFn = None) -> Dict:
    """Compatibility helper for plain-text summarization."""
    fake_pages = [{"page": 1, "text": text}]
    return summarize_pages(fake_pages, [1], length=length, progress=progress)
