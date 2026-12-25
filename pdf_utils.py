"""PDF validation and text extraction helpers."""

from __future__ import annotations

import re
from collections import Counter
from io import BytesIO
from typing import Dict, Iterable, List, Set, Tuple

from pypdf import PdfReader
from pypdf.errors import PdfReadError, PdfStreamError


MAX_FILE_BYTES = 25 * 1024 * 1024
PDF_MAGIC = b"%PDF"


class PdfError(Exception):
    """Raised when a PDF cannot be accepted or read."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def human_size(num_bytes: int) -> str:
    units = ["B", "KB", "MB", "GB"]
    size = float(num_bytes)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


def validate_upload(filename: str, data: bytes) -> None:
    if not filename:
        raise PdfError("No file was provided.")
    if not filename.lower().endswith(".pdf"):
        raise PdfError("Only PDF files are supported. Please upload a .pdf file.")
    if not data:
        raise PdfError("The uploaded file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise PdfError("This PDF is larger than 25 MB. Please upload a smaller file.")
    header = data.lstrip()[:8]
    if not header.startswith(PDF_MAGIC):
        raise PdfError("This file is not a valid PDF. The file header is missing or damaged.")


LIST_ITEM_RE = re.compile(r"^(?:[-*•]|\d+[.)])\s+")
MARGIN_LINE_LIMIT = 3
MIN_REPEAT_PAGES = 2
REPEAT_RATIO = 0.6


def _clean_page_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _normalize_margin_line(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip().lower()


def _page_lines(text: str) -> List[str]:
    return [line.strip() for line in (text or "").splitlines()]


def _margin_candidates(text: str) -> List[str]:
    lines = [line for line in _page_lines(text) if line]
    if not lines:
        return []
    edge = min(MARGIN_LINE_LIMIT, len(lines))
    candidates = lines[:edge] + lines[-edge:]
    unique = []
    seen = set()
    for line in candidates:
        key = _normalize_margin_line(line)
        if len(key) < 3 or len(key) > 120 or key in seen:
            continue
        seen.add(key)
        unique.append(key)
    return unique


def _repeated_margin_lines(pages: Iterable[Dict]) -> Set[str]:
    texts = [page.get("text") or "" for page in pages if (page.get("text") or "").strip()]
    if len(texts) < MIN_REPEAT_PAGES:
        return set()

    counts: Counter[str] = Counter()
    for text in texts:
        counts.update(_margin_candidates(text))

    threshold = max(MIN_REPEAT_PAGES, int(len(texts) * REPEAT_RATIO + 0.999))
    return {line for line, count in counts.items() if count >= threshold}


def _strip_repeated_lines(text: str, repeated: Set[str]) -> str:
    if not text or not repeated:
        return text
    kept = []
    for line in _page_lines(text):
        if line and _normalize_margin_line(line) in repeated:
            continue
        kept.append(line)
    cleaned = "\n".join(kept)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _looks_like_heading(line: str) -> bool:
    if not line or len(line) > 80:
        return False
    if line[-1] in ".!?,;:":
        return False
    if LIST_ITEM_RE.match(line):
        return False
    return len(line.split()) <= 12


def _should_unwrap(previous: str, current: str) -> bool:
    if not previous or not current:
        return False
    if LIST_ITEM_RE.match(current) or LIST_ITEM_RE.match(previous):
        return False
    if previous.endswith("-"):
        return True
    if previous[-1] in ".!?":
        return current[0].islower()
    if previous[-1] in ",;:":
        return True
    if current[0].islower():
        return True
    if _looks_like_heading(previous):
        return False
    return True


def _unwrap_page_text(text: str) -> str:
    if not text:
        return ""

    paragraphs: List[str] = []
    buffer = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            if buffer:
                paragraphs.append(buffer)
                buffer = ""
            if paragraphs and paragraphs[-1] != "":
                paragraphs.append("")
            continue
        if not buffer:
            buffer = line
            continue
        if _should_unwrap(buffer, line):
            joiner = "" if buffer.endswith("-") else " "
            buffer = buffer.rstrip("-") + joiner + line
        else:
            paragraphs.append(buffer)
            buffer = line
    if buffer:
        paragraphs.append(buffer)

    cleaned = "\n".join(paragraphs)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _refresh_page_stats(page: Dict) -> None:
    text = page.get("text") or ""
    page["text"] = text
    page["wordCount"] = len(re.findall(r"\S+", text))
    page["charCount"] = len(text)


def clean_document_pages(pages: List[Dict]) -> List[Dict]:
    repeated = _repeated_margin_lines(pages)
    cleaned_pages = []
    for page in pages:
        text = _strip_repeated_lines(page.get("text") or "", repeated)
        text = _unwrap_page_text(text)
        updated = dict(page)
        updated["text"] = text
        _refresh_page_stats(updated)
        cleaned_pages.append(updated)
    return cleaned_pages


def extract_document(data: bytes) -> Tuple[int, List[Dict]]:
    try:
        reader = PdfReader(BytesIO(data), strict=False)
    except (PdfReadError, PdfStreamError, ValueError, OSError) as exc:
        raise PdfError(
            "This PDF appears to be corrupted or unreadable. Please try another file."
        ) from exc

    if getattr(reader, "is_encrypted", False):
        try:
            unlocked = reader.decrypt("")
        except Exception as exc:
            raise PdfError(
                "This PDF is password-protected and cannot be opened."
            ) from exc
        if unlocked == 0:
            raise PdfError("This PDF is password-protected and cannot be opened.")

    try:
        page_count = len(reader.pages)
    except Exception as exc:
        raise PdfError(
            "This PDF appears to be corrupted or unreadable. Please try another file."
        ) from exc

    if page_count < 1:
        raise PdfError("This PDF has no pages.")

    pages = []
    extracted_any = False
    for index, page in enumerate(reader.pages, start=1):
        try:
            raw = page.extract_text() or ""
        except Exception:
            raw = ""
        text = _clean_page_text(raw)
        if text:
            extracted_any = True
        pages.append({"page": index, "text": text})

    if not extracted_any:
        raise PdfError(
            "No selectable text was found in this PDF. Scanned image-only files cannot be summarized yet."
        )

    pages = clean_document_pages(pages)
    if not any(page.get("text") for page in pages):
        raise PdfError(
            "No selectable text was found in this PDF. Scanned image-only files cannot be summarized yet."
        )

    return page_count, pages
