import gemini_client
import rag
import summarizer
from rag import RagError, ask_document, chunk_pages, combine_indices, cosine_similarity, retrieve_chunks


def test_chunk_pages_keeps_page_numbers_and_overlap():
    pages = [
        {"page": 1, "text": "Alpha sentence. " * 80},
        {"page": 2, "text": "Beta sentence. " * 80},
    ]
    chunks = chunk_pages(pages)
    assert len(chunks) >= 2
    assert {chunk["page"] for chunk in chunks} == {1, 2}
    assert all(chunk["text"] for chunk in chunks)


def test_retrieve_chunks_ranks_by_similarity(monkeypatch):
    index = {
        "chunks": [
            {"page": 1, "text": "The trial included 42 students.", "embedding": [1.0, 0.0]},
            {"page": 2, "text": "Unrelated weather notes.", "embedding": [0.0, 1.0]},
        ]
    }
    monkeypatch.setattr(rag, "embed_texts", lambda texts, task_type: [[0.9, 0.1]])
    selected = retrieve_chunks(index, "How many students were in the trial?", top_k=1)
    assert selected[0]["page"] == 1
    assert "42 students" in selected[0]["text"]
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0


def test_ask_document_returns_grounded_answer(monkeypatch):
    monkeypatch.setattr(
        rag,
        "retrieve_chunks",
        lambda index, question, top_k=4: [
            {"page": 5, "text": "Average reading time fell by 37%.", "score": 0.91}
        ],
    )
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda question, chunks, history=None: {"answer": "Reading time fell by 37%.", "pages": [5]},
    )
    result = ask_document({"chunks": [{"page": 5, "text": "x", "embedding": [1.0]}]}, "What changed?")
    assert "37%" in result["answer"]
    assert result["pages"] == [5]
    assert result["sources"][0]["page"] == 5
    assert result["grounded"] is True
    assert result["citations"][0]["page"] == 5


def test_rag_shares_pacer_and_handles_daily_quota(monkeypatch):
    assert rag.PACER is gemini_client.PACER
    assert summarizer.PACER is gemini_client.PACER

    paced = []
    monkeypatch.setattr(gemini_client.PACER, "wait", lambda prompt, max_output_tokens=0, progress=None: paced.append((prompt, max_output_tokens)))

    def fail_daily():
        raise Exception("429 RESOURCE_EXHAUSTED GenerateRequestsPerDay exceeded")

    try:
        rag._with_retries(fail_daily, "answer the question", pace_text="hello world", max_output_tokens=100)
        assert False, "expected RagError"
    except RagError as exc:
        assert exc.status_code == 429
        assert "daily" in exc.message.lower()
    assert paced == [("hello world", 100)]


def test_combine_indices_and_multi_pdf_ask_preserve_filenames(monkeypatch):
    docs = [
        {
            "id": "doc-a",
            "filename": "alpha.pdf",
            "index": {
                "embedModel": "test-embed",
                "chunks": [{"page": 1, "text": "Alpha trial had 42 students.", "embedding": [1.0, 0.0]}],
            },
        },
        {
            "id": "doc-b",
            "filename": "beta.pdf",
            "index": {
                "embedModel": "test-embed",
                "chunks": [{"page": 2, "text": "Beta report had 18 teachers.", "embedding": [0.95, 0.1]}],
            },
        },
    ]
    combined = combine_indices(docs)
    assert combined["chunkCount"] == 2
    assert combined["documentCount"] == 2
    assert combined["filenames"] == ["alpha.pdf", "beta.pdf"]

    monkeypatch.setattr(rag, "embed_texts", lambda texts, task_type: [[0.98, 0.05]])
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda question, chunks, history=None: {
            "answer": "Alpha trial had 42 students and beta report had 18 teachers.",
            "pages": [1, 2],
            "citations": [
                {"filename": "alpha.pdf", "page": 1, "quote": "Alpha trial had 42 students."},
                {"filename": "beta.pdf", "page": 2, "quote": "Beta report had 18 teachers."},
            ],
        },
    )
    result = ask_document(combined, "How many students and teachers were reported?", scope="all")
    assert result["scope"] == "all"
    assert {item["filename"] for item in result["sources"]} == {"alpha.pdf", "beta.pdf"}
    assert {item["filename"] for item in result["citations"]} == {"alpha.pdf", "beta.pdf"}
    assert result["grounded"] is True
    assert result["confidence"]["label"] == "high"


def test_ask_document_abstains_when_retrieval_is_weak(monkeypatch):
    monkeypatch.setattr(
        rag,
        "retrieve_chunks",
        lambda index, question, top_k=4: [
            {"page": 1, "text": "This page talks about uploading PDFs.", "score": 0.11}
        ],
    )
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda question, chunks, history=None: (_ for _ in ()).throw(AssertionError("should not generate")),
    )
    result = ask_document({"chunks": [{"page": 1, "text": "x", "embedding": [1.0]}]}, "What is the revenue?")
    assert result["abstained"] is True
    assert "enough information" in result["answer"].lower()


def test_ask_document_redacts_secrets_from_answers_and_sources(monkeypatch):
    monkeypatch.setattr(
        rag,
        "retrieve_chunks",
        lambda index, question, top_k=4: [
            {
                "page": 2,
                "text": "Internal access uses api_key=super-secret-value for the trial.",
                "score": 0.88,
            }
        ],
    )
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda question, chunks, history=None: {
            "answer": "The trial key is api_key=super-secret-value.",
            "pages": [2],
        },
    )
    result = ask_document({"chunks": [{"page": 2, "text": "x", "embedding": [1.0]}]}, "What key is used?")
    assert "super-secret-value" not in result["answer"]
    assert "super-secret-value" not in result["sources"][0]["snippet"]
    assert "[REDACTED SECRET]" in result["answer"]


def test_followup_rewrites_question_before_retrieval(monkeypatch):
    seen = {}

    monkeypatch.setattr(
        rag,
        "rewrite_followup",
        lambda question, history: "What was the second finding?",
    )

    def retrieve(index, question, top_k=4, query_vector=None):
        seen["question"] = question
        return [
            {
                "page": 5,
                "text": "The second finding was a 37% drop in reading time.",
                "score": 0.9,
            }
        ]

    monkeypatch.setattr(rag, "retrieve_chunks", retrieve)
    def answer(question, chunks, history=None):
        seen["answered"] = question
        seen["history"] = history
        return {
            "answer": "The second finding was a 37% drop in reading time.",
            "pages": [5],
            "citations": [
                {"page": 5, "quote": "The second finding was a 37% drop in reading time."}
            ],
        }

    monkeypatch.setattr(rag, "answer_question", answer)
    history = [
        {"role": "user", "text": "What were the two main findings?"},
        {"role": "assistant", "text": "The first was 42 students. The second was a 37% drop."},
    ]
    result = ask_document(
        {"chunks": [{"page": 5, "text": "x", "embedding": [1.0]}]},
        "What about the second one?",
        history=history,
    )
    assert seen["question"] == "What was the second finding?"
    assert seen["answered"] == "What was the second finding?"
    assert seen["history"]
    assert "37%" in result["answer"]
    assert result["citations"][0]["page"] == 5


def test_rag_shares_pacer_and_handles_daily_quota(monkeypatch):
    assert rag.PACER is gemini_client.PACER
    assert summarizer.PACER is gemini_client.PACER

    paced = []
    monkeypatch.setattr(gemini_client.PACER, "wait", lambda prompt, max_output_tokens=0, progress=None: paced.append((prompt, max_output_tokens)))

    def fail_daily():
        raise Exception("429 RESOURCE_EXHAUSTED GenerateRequestsPerDay exceeded")

    try:
        rag._with_retries(fail_daily, "answer the question", pace_text="hello world", max_output_tokens=100)
        assert False, "expected RagError"
    except RagError as exc:
        assert exc.status_code == 429
        assert "daily" in exc.message.lower()
    assert paced == [("hello world", 100)]


def test_combine_indices_and_multi_pdf_ask_preserve_filenames(monkeypatch):
    docs = [
        {
            "id": "doc-a",
            "filename": "alpha.pdf",
            "index": {
                "embedModel": "test-embed",
                "chunks": [{"page": 1, "text": "Alpha trial had 42 students.", "embedding": [1.0, 0.0]}],
            },
        },
        {
            "id": "doc-b",
            "filename": "beta.pdf",
            "index": {
                "embedModel": "test-embed",
                "chunks": [{"page": 2, "text": "Beta report had 18 teachers.", "embedding": [0.95, 0.1]}],
            },
        },
    ]
    combined = combine_indices(docs)
    assert combined["chunkCount"] == 2
    assert combined["documentCount"] == 2
    assert combined["filenames"] == ["alpha.pdf", "beta.pdf"]

    monkeypatch.setattr(rag, "embed_texts", lambda texts, task_type: [[0.98, 0.05]])
    monkeypatch.setattr(
        rag,
        "answer_question",
        lambda question, chunks, history=None: {
            "answer": "Alpha trial had 42 students and beta report had 18 teachers.",
            "pages": [1, 2],
            "citations": [
                {"filename": "alpha.pdf", "page": 1, "quote": "Alpha trial had 42 students."},
                {"filename": "beta.pdf", "page": 2, "quote": "Beta report had 18 teachers."},
            ],
        },
    )
    result = ask_document(combined, "How many students and teachers were reported?", scope="all")
    assert result["scope"] == "all"
    assert {item["filename"] for item in result["sources"]} == {"alpha.pdf", "beta.pdf"}
    assert {item["filename"] for item in result["citations"]} == {"alpha.pdf", "beta.pdf"}
    assert result["grounded"] is True
