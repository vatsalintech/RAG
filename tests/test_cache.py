import rag
from cache import (
    empty_query_cache,
    get_cached_embedding,
    index_content_hash,
    invalidate_query_cache,
    load_query_cache,
    save_query_cache,
    store_cached_embedding,
    store_query_cache_entry,
)
from rag import ask_document, cosine_similarity, embed_texts


INDEX = {
    "embedModel": "test-embed",
    "chunkCount": 1,
    "chunks": [{"page": 5, "text": "The trial included 42 students.", "embedding": [1.0, 0.0]}],
}


def test_exact_query_cache_skips_generation(monkeypatch):
    cache = empty_query_cache(INDEX, "chat", "test-embed")
    store_query_cache_entry(
        cache,
        "How many students were in the trial?",
        [1.0, 0.0],
        {
            "answer": "There were 42 students.",
            "pages": [5],
            "sources": [{"page": 5, "snippet": "The trial included 42 students."}],
        },
        [{"page": 5, "text": "The trial included 42 students.", "score": 0.99}],
    )
    monkeypatch.setattr(
        rag,
        "retrieve_chunks",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("should not retrieve")),
    )
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("should not generate")),
    )
    result = ask_document(INDEX, "How many students were in the trial?", cache=cache)
    assert result["answer"] == "There were 42 students."
    assert result["cacheHit"] == "exact"


def test_semantic_query_cache_reuses_similar_question(monkeypatch):
    cache = empty_query_cache(INDEX, "chat", "test-embed")
    store_query_cache_entry(
        cache,
        "How many students were in the trial?",
        [1.0, 0.0],
        {
            "answer": "There were 42 students.",
            "pages": [5],
            "sources": [{"page": 5, "snippet": "The trial included 42 students."}],
        },
        [{"page": 5, "text": "The trial included 42 students.", "score": 0.99}],
    )
    monkeypatch.setattr(rag, "embed_texts", lambda texts, task_type: [[0.99, 0.01]])
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("should not generate")),
    )
    result = ask_document(INDEX, "What was the trial size?", cache=cache)
    assert result["answer"] == "There were 42 students."
    assert result["cacheHit"] == "semantic"
    assert cosine_similarity([1.0, 0.0], [0.99, 0.01]) > 0.92


def test_retrieval_cache_reuses_chunks(monkeypatch):
    cache = empty_query_cache(INDEX, "chat", "test-embed")
    store_query_cache_entry(
        cache,
        "How many students were in the trial?",
        [1.0, 0.0],
        {"answer": "old", "pages": [5], "sources": []},
        [{"page": 5, "text": "The trial included 42 students.", "score": 0.99}],
    )
    monkeypatch.setattr(rag, "embed_texts", lambda texts, task_type: [[0.91, 0.414608]])
    monkeypatch.setattr(
        rag,
        "retrieve_chunks",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("should not retrieve")),
    )
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda question, chunks, history=None: {"answer": "The trial included 42 students.", "pages": [5]},
    )
    result = ask_document(INDEX, "Tell me the student count from the study.", cache=cache)
    assert "42" in result["answer"]
    assert result["sources"][0]["page"] == 5


def test_embedding_cache_reuses_vectors(monkeypatch):
    calls = {"count": 0}

    def fake_client():
        raise AssertionError("Gemini should not be called for a cached embedding")

    store_cached_embedding("gemini-embedding-001", "RETRIEVAL_QUERY", "cached question", [0.2, 0.8])
    monkeypatch.setattr(rag, "_embed_model", lambda: "gemini-embedding-001")
    monkeypatch.setattr(rag, "_get_client", fake_client)
    vectors = embed_texts(["cached question"], task_type="RETRIEVAL_QUERY")
    assert vectors == [[0.2, 0.8]]
    assert get_cached_embedding("gemini-embedding-001", "RETRIEVAL_QUERY", "cached question") == [0.2, 0.8]
    assert calls["count"] == 0


def test_query_cache_invalidates_when_index_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("ASKPDF_STORE", str(tmp_path))
    cache = empty_query_cache(INDEX, "chat", "test-embed")
    store_query_cache_entry(
        cache,
        "How many students were in the trial?",
        [1.0, 0.0],
        {"answer": "42", "pages": [5], "sources": []},
        [{"page": 5, "text": "42 students", "score": 1.0}],
    )
    save_query_cache("doc1", cache)
    loaded = load_query_cache("doc1", INDEX, "chat", "test-embed")
    assert loaded["entries"]

    changed = {**INDEX, "chunkCount": 2}
    reloaded = load_query_cache("doc1", changed, "chat", "test-embed")
    assert reloaded["entries"] == []

    reindexed_same_count = {
        **INDEX,
        "chunks": [{"page": 5, "text": "The trial included 99 students.", "embedding": [1.0, 0.0]}],
    }
    reloaded_same_count = load_query_cache("doc1", reindexed_same_count, "chat", "test-embed")
    assert reloaded_same_count["entries"] == []

    reindexed_page_change = {
        **INDEX,
        "chunks": [{"page": 6, "text": "The trial included 42 students.", "embedding": [1.0, 0.0]}],
    }
    reloaded_page_change = load_query_cache("doc1", reindexed_page_change, "chat", "test-embed")
    assert reloaded_page_change["entries"] == []

    doc_a = {
        **INDEX,
        "chunks": [{"docId": "a", "page": 5, "text": "The trial included 42 students.", "embedding": [1.0, 0.0]}],
    }
    doc_b = {
        **INDEX,
        "chunks": [{"docId": "b", "page": 5, "text": "The trial included 42 students.", "embedding": [1.0, 0.0]}],
    }
    assert index_content_hash(doc_a) != index_content_hash(doc_b)

    invalidate_query_cache("doc1")
    assert load_query_cache("doc1", INDEX, "chat", "test-embed")["entries"] == []


def test_followup_cache_is_separated_by_history(monkeypatch):
    cache = empty_query_cache(INDEX, "chat", "test-embed")
    store_query_cache_entry(
        cache,
        "What about the second one?",
        [1.0, 0.0],
        {
            "answer": "The second finding was a 37% drop.",
            "pages": [5],
            "sources": [{"page": 5, "snippet": "37% drop"}],
        },
        [{"page": 5, "text": "The second finding was a 37% drop.", "score": 0.99}],
        context="user: what were the findings?\nassistant: first 42 students, second 37% drop.",
    )
    monkeypatch.setattr(rag, "rewrite_followup", lambda question, history: "What was the second finding?")
    monkeypatch.setattr(rag, "embed_texts", lambda texts, task_type: [[0.2, 0.8]])
    monkeypatch.setattr(
        rag,
        "retrieve_chunks",
        lambda *args, **kwargs: [
            {"page": 5, "text": "The second finding was a 37% drop in reading time.", "score": 0.91}
        ],
    )
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda question, chunks, history=None: {
            "answer": "The second finding was a 37% drop in reading time.",
            "pages": [5],
        },
    )
    result = ask_document(
        INDEX,
        "What about the second one?",
        cache=cache,
        history=[
            {"role": "user", "text": "How many schools were studied?"},
            {"role": "assistant", "text": "The report covered 12 schools, then 19."},
        ],
    )
    assert result.get("cacheHit") != "exact"
    assert "37%" in result["answer"]
