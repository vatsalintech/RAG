from quality import (
    ABSTAIN_MESSAGE,
    apply_answer_quality,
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
