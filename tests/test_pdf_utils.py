from pathlib import Path

from pdf_utils import (
    PdfError,
    _unwrap_page_text,
    clean_document_pages,
    extract_document,
    validate_upload,
)


SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "sample.pdf"


def test_validate_rejects_non_pdf_header():
    try:
        validate_upload("notes.pdf", b"not a pdf")
        assert False, "expected PdfError"
    except PdfError as exc:
        assert "not a valid PDF" in exc.message


def test_sample_pdf_extracts_pages():
    data = SAMPLE.read_bytes()
    validate_upload("sample.pdf", data)
    page_count, pages = extract_document(data)
    assert page_count >= 1
    assert len(pages) == page_count
    assert any(page["text"] for page in pages)
    assert "extraction, and summarization." in pages[0]["text"]


def test_unwraps_hard_line_breaks_into_paragraphs():
    raw = (
        "Upload and Preview\n"
        "The user can upload a PDF from a computer and inspect it inside the\n"
        "application.\n"
        "\n"
        "The interface shows the filename, file size, and total page count."
    )
    cleaned = _unwrap_page_text(raw)
    assert cleaned.startswith("Upload and Preview\n")
    assert "inside the application." in cleaned
    assert "the\napplication" not in cleaned


def test_removes_repeated_headers_and_footers():
    pages = [
        {
            "page": 1,
            "text": "Journal of Testing\nConfidential\nFirst page body text continues here.\nPage footer",
        },
        {
            "page": 2,
            "text": "Journal of Testing\nConfidential\nSecond page body text continues here.\nPage footer",
        },
        {
            "page": 3,
            "text": "Journal of Testing\nConfidential\nThird page body text continues here.\nPage footer",
        },
    ]
    cleaned = clean_document_pages(pages)
    for page in cleaned:
        assert "Journal of Testing" not in page["text"]
        assert "Confidential" not in page["text"]
        assert "Page footer" not in page["text"]
        assert "body text continues here." in page["text"]
