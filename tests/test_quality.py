from quality import (
    ABSTAIN_MESSAGE,
    apply_answer_quality,
    build_citations,
    extract_claims,
    find_contradictions,
    retrieval_confidence,
    verify_claims,
)


CHUNKS = [
    {
        "page": 5,
        "text": "In a classroom trial with 42 students, average reading time fell by 37%.",
        "score": 0.84,
    }
]


def test_confidence_uses_best_retrieval_score():
    confidence = retrieval_confidence(CHUNKS)
    assert confidence["label"] == "high"
    assert confidence["sufficient"] is True
    assert retrieval_confidence([{"page": 1, "text": "Unrelated", "score": 0.12}])["sufficient"] is False


def test_claim_verification_detects_unsupported_numbers():
    ok = verify_claims("There were 42 students.", CHUNKS)
    bad = verify_claims("There were 99 students.", CHUNKS)
    assert ok["ok"] is True
    assert bad["ok"] is False
    assert "99" in bad["unsupported"]


def test_incidental_years_and_page_refs_are_not_claims():
    assert extract_claims("There were 42 students in 2026. See page 5.") == ["42"]


def test_material_numbers_can_be_verified_against_full_document_text():
    chunks = [{"page": 5, "text": "Average reading time fell by 37%.", "score": 0.84}]
    document_text = (
        "The 2026 classroom trial included 42 students. "
        "Average reading time fell by 37%."
    )
    result = verify_claims(
        "There were 42 students in 2026.",
        chunks,
        document_text=document_text,
    )
    assert result["ok"] is True
    assert "42" in result["supported"]


def test_quality_check_abstains_when_claims_are_unsupported():
    result = apply_answer_quality(
        {"answer": "There were 99 students.", "pages": [5]},
        CHUNKS,
    )
    assert result["abstained"] is True
    assert result["answer"] == ABSTAIN_MESSAGE
    assert result["grounded"] is False


def test_quality_check_keeps_supported_answer_and_citations():
    result = apply_answer_quality(
        {"answer": "There were 42 students.", "pages": [5]},
        CHUNKS,
    )
    assert result["abstained"] is False
    assert result["grounded"] is True
    assert result["citations"][0]["page"] == 5
    assert "42 students" in result["citations"][0]["quote"]
    assert result["confidence"]["label"] == "high"


def test_quality_check_keeps_year_when_number_is_in_full_pdf():
    result = apply_answer_quality(
        {"answer": "There were 42 students in 2026.", "pages": [5]},
        CHUNKS,
        document_text="The 2026 trial included 42 students. Average reading time fell by 37%.",
    )
    assert result["abstained"] is False
    assert "42 students" in result["answer"]


def test_quality_check_accepts_numbers_found_elsewhere_in_the_pdf():
    result = apply_answer_quality(
        {"answer": "Funding was 1.2 million.", "pages": [5]},
        [{"page": 5, "text": "Average reading time fell by 37%.", "score": 0.8}],
        document_text="Funding was 1.2 million. Average reading time fell by 37%.",
    )
    assert result["abstained"] is False
    assert "1.2" in result["answer"]


def test_citations_keep_verified_model_quotes():
    citations = build_citations(
        CHUNKS,
        [5],
        answer="There were 42 students.",
        model_citations=[{"page": 5, "quote": "classroom trial with 42 students"}],
    )
    assert citations[0]["quote"] == "classroom trial with 42 students"


def test_citations_drop_unrelated_model_quotes():
    citations = build_citations(
        [
            {
                "page": 1,
                "text": "The appendix lists unrelated weather notes from the archive.",
                "score": 0.71,
            },
            *CHUNKS,
        ],
        [5],
        answer="There were 42 students.",
        model_citations=[
            {
                "page": 1,
                "quote": "The appendix lists unrelated weather notes from the archive.",
            }
        ],
    )
    assert citations
    assert citations[0]["page"] == 5
    assert "42 students" in citations[0]["quote"]


def test_contradiction_detection_flags_conflicting_claims():
    conflicts = find_contradictions(
        [
            {"page": 2, "text": "The report covered 12 schools in the first draft."},
            {"page": 6, "text": "The report covered 19 schools after revision."},
        ]
    )
    assert conflicts
    assert "12" in conflicts[0]["detail"]
    assert "19" in conflicts[0]["detail"]
