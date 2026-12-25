import json

import summarizer
from summarizer import SummarizerError, _chunk_pages, summarize_pages


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeModels:
    def __init__(self, handler):
        self.handler = handler
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        return self.handler(self.calls, kwargs)


class FakeClient:
    def __init__(self, handler):
        self.models = FakeModels(handler)


def _final_json(summary="A concise overview of the document.", takeaways=None):
    payload = {
        "length": "medium",
        "summary": summary,
        "takeaways": takeaways or ["First takeaway", "Second takeaway"],
    }
    return json.dumps(payload)


def test_chunk_pages_splits_long_documents():
    pages = [
        {"page": index, "text": ("word " * 4000).strip()}
        for index in range(1, 6)
    ]
    chunks = _chunk_pages(pages, target_chars=20_000)
    assert len(chunks) >= 2
    assert chunks[0]["pages"][0] == 1
    assert chunks[-1]["pages"][-1] == 5


def test_rate_limit_retries_then_succeeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(summarizer.time, "sleep", lambda seconds: sleeps.append(seconds))
    monkeypatch.setattr(summarizer, "_api_key", lambda: "test-key")

    def handler(call_number, _kwargs):
        if call_number == 1:
            raise Exception("429 RESOURCE_EXHAUSTED retryDelay: 3")
        return FakeResponse(_final_json())

    monkeypatch.setattr(summarizer, "_get_client", lambda: FakeClient(handler))

    progress = []
    pages = [{"page": 1, "text": "This document explains a small research finding in plain language."}]
    result = summarize_pages(pages, [1], length="medium", progress=progress.append)

    assert result["summary"].startswith("A concise overview")
    assert sleeps == [3]
    assert any(item.get("status") == "retrying" for item in progress)


def test_rate_limit_gives_up_after_retries(monkeypatch):
    monkeypatch.setattr(summarizer.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(summarizer, "_api_key", lambda: "test-key")
    def always_quota(*_args):
        raise Exception("quota exceeded")

    monkeypatch.setattr(summarizer, "_get_client", lambda: FakeClient(always_quota))

    pages = [{"page": 1, "text": "A short source paragraph with enough words to summarize."}]
    try:
        summarize_pages(pages, [1], length="short")
        assert False, "expected SummarizerError"
    except SummarizerError as exc:
        assert exc.status_code == 429
        assert "retries" in exc.message
