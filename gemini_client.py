"""Shared Gemini API client, retry handling, and free-tier rate-limit pacing."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Callable, Dict, List, Optional, Type

from google import genai


DEFAULT_CHAT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_EMBED_MODEL = "gemini-embedding-001"
MAX_GEMINI_ATTEMPTS = 5
# Stay under typical gemini-3.5-flash-lite free-tier limits (about 15 RPM / 250K TPM).
DEFAULT_FREE_TIER_RPM = 12
DEFAULT_FREE_TIER_TPM = 200_000
RETRY_DELAY_RE = re.compile(r"retry(?:Delay|_delay)?['\":\s]+(\d+)", re.I)

ProgressFn = Optional[Callable[[dict], None]]


class GeminiApiError(Exception):
    """Default error raised by shared Gemini helpers."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def api_key() -> str:
    return (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()


def chat_model() -> str:
    return (os.environ.get("GEMINI_MODEL") or DEFAULT_CHAT_MODEL).strip()


def embed_model() -> str:
    return (os.environ.get("GEMINI_EMBED_MODEL") or DEFAULT_EMBED_MODEL).strip()


def get_client(error_cls: Type[Exception] = GeminiApiError) -> genai.Client:
    key = api_key()
    if not key:
        raise error_cls(
            "Gemini API key is missing. Add GEMINI_API_KEY to a .env file in the project folder.",
            503,
        )
    return genai.Client(api_key=key)


def is_rate_limit(message: str) -> bool:
    lowered = message.lower()
    return any(
        token in lowered
        for token in ("429", "resource_exhausted", "quota", "rate limit", "rate_limit")
    )


def is_transient(message: str) -> bool:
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


def is_daily_quota(message: str) -> bool:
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


def raw_retry_delay(exc: Exception) -> Optional[int]:
    match = RETRY_DELAY_RE.search(str(exc))
    if not match:
        return None
    return max(1, int(match.group(1)))


def retry_wait_seconds(exc: Exception, attempt: int) -> int:
    delay = raw_retry_delay(exc)
    if delay is not None:
        return max(1, min(delay, 60))
    return min(2 ** attempt, 20)


def free_tier_rpm() -> int:
    raw = (os.environ.get("GEMINI_FREE_TIER_RPM") or str(DEFAULT_FREE_TIER_RPM)).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_FREE_TIER_RPM


def free_tier_tpm() -> int:
    raw = (os.environ.get("GEMINI_FREE_TIER_TPM") or str(DEFAULT_FREE_TIER_TPM)).strip()
    try:
        return max(1000, int(raw))
    except ValueError:
        return DEFAULT_FREE_TIER_TPM


def estimate_tokens(prompt: str, max_output_tokens: int) -> int:
    return max(1, (len(prompt or "") // 4) + max(0, int(max_output_tokens or 0)))


def _report(progress: ProgressFn, **payload) -> None:
    if progress:
        progress(payload)


class GeminiPacer:
    """Space Gemini requests so free-tier RPM/TPM limits are less likely to trip."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: List[tuple[float, int]] = []

    def reset(self) -> None:
        with self._lock:
            self._events = []

    def wait(self, prompt: str, max_output_tokens: int = 1400, progress: ProgressFn = None) -> None:
        tokens = estimate_tokens(prompt, max_output_tokens)
        while True:
            with self._lock:
                now = time.time()
                self._events = [(stamp, count) for stamp, count in self._events if now - stamp < 60]
                wait = 0.0
                if len(self._events) >= free_tier_rpm():
                    wait = max(wait, 60 - (now - self._events[0][0]) + 0.05)
                used = sum(count for _, count in self._events)
                if self._events and used + tokens > free_tier_tpm():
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


def call_with_retries(
    action: Callable,
    *,
    label: str,
    error_cls: Type[Exception] = GeminiApiError,
    max_attempts: int = MAX_GEMINI_ATTEMPTS,
    pace_text: Optional[str] = None,
    max_output_tokens: int = 0,
    progress: ProgressFn = None,
    before_call: Optional[Callable[[], None]] = None,
):
    last_error: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            if pace_text is not None:
                PACER.wait(pace_text, max_output_tokens=max_output_tokens, progress=progress)
            if before_call:
                before_call()
            return action()
        except error_cls:
            raise
        except Exception as exc:
            last_error = exc
            message = str(exc)
            lowered = message.lower()
            if "api key" in lowered or "permission" in lowered or "401" in lowered:
                raise error_cls(
                    "Gemini rejected the API key. Check GEMINI_API_KEY in your .env file.",
                    503,
                ) from exc
            if is_daily_quota(message):
                raise error_cls(
                    "Gemini free-tier daily limit was reached. Try again after the quota resets.",
                    429,
                ) from exc
            raw_delay = raw_retry_delay(exc)
            if is_rate_limit(message) and raw_delay is not None and raw_delay > 90:
                raise error_cls(
                    "Gemini free-tier daily limit was reached. Try again after the quota resets.",
                    429,
                ) from exc
            retryable = is_rate_limit(message) or is_transient(message)
            if retryable and attempt < max_attempts:
                wait = retry_wait_seconds(exc, attempt)
                reason = (
                    "Gemini free-tier limit reached"
                    if is_rate_limit(message)
                    else "Gemini is busy"
                )
                _report(
                    progress,
                    status="retrying",
                    message=(
                        f"{reason}. Retrying "
                        f"({attempt}/{max_attempts - 1})…"
                    ),
                )
                time.sleep(wait)
                _report(progress, status="running", message="Trying Gemini again…")
                continue
            if is_rate_limit(message):
                raise error_cls(
                    "Gemini free-tier limit was still reached after several retries. Wait a minute and try again.",
                    429,
                ) from exc
            if is_transient(message):
                raise error_cls(
                    "Gemini is currently busy. Please try again in a minute.",
                    503,
                ) from exc
            raise error_cls(
                f"Gemini could not {label} right now. Please try again.",
                502,
            ) from exc

    raise error_cls(
        f"Gemini could not {label} right now. Please try again.",
        502,
    ) from last_error


def extract_json(raw: str, *, error_cls: Type[Exception] = GeminiApiError) -> Dict:
    text = (raw or "").strip()
    if not text:
        raise error_cls("Gemini returned an empty response. Please try again.")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            raise error_cls("Gemini returned a response that could not be parsed.")
        data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise error_cls("Gemini returned an unexpected response format.")
    return data
