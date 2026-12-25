"""Export a generated summary as plain text or PDF."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from fpdf import FPDF


FONT_CANDIDATES = [
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    Path("/Library/Fonts/Arial.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
]


def scope_label(result: Dict) -> str:
    return {
        "document": "Entire document",
        "page": f"Page {result['pages'][0]}",
        "pages": "Pages " + ", ".join(str(page) for page in result["pages"]),
        "all": "All uploaded PDFs",
    }.get(result.get("scope", "document"), "Entire document")


def build_export_text(document: Dict, result: Dict) -> str:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"Summary of {('all uploaded PDFs' if result.get('scope') == 'all' else document['filename'])}",
        f"Generated: {stamp}",
        f"Scope: {scope_label(result)}",
        f"Length: {result['length'].title()}",
        (
            "Documents: " + ", ".join(result.get("filenames") or [])
            if result.get("scope") == "all"
            else f"Pages: {document['pageCount']}"
        ),
        "",
        "SUMMARY",
        result["summary"] or "No summary could be generated.",
        "",
        "IMPORTANT TAKEAWAYS",
    ]
    if result.get("takeaways"):
        lines.extend(f"- {item}" for item in result["takeaways"])
    else:
        lines.append("- No takeaways were extracted.")
    return "\n".join(lines).strip() + "\n"


def _find_font() -> Optional[Path]:
    for path in FONT_CANDIDATES:
        if path.is_file():
            return path
    return None


def _safe_text(text: str, unicode_ok: bool) -> str:
    if unicode_ok:
        return text
    return text.encode("latin-1", "replace").decode("latin-1")


def _write_line(pdf: FPDF, text: str, height: float = 7) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, height, text, new_x="LMARGIN", new_y="NEXT")


def build_export_pdf(document: Dict, result: Dict) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    font_path = _find_font()
    unicode_ok = bool(font_path)
    family = "Helvetica"
    if font_path:
        pdf.add_font("Export", fname=str(font_path))
        family = "Export"

    pdf.set_font(family, "B" if family == "Helvetica" else "", 16)
    title = "all uploaded PDFs" if result.get("scope") == "all" else document["filename"]
    _write_line(pdf, _safe_text(f"Summary of {title}", unicode_ok), 9)
    pdf.ln(4)

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf.set_font(family, size=11)
    for line in (
        f"Generated: {stamp}",
        f"Scope: {scope_label(result)}",
        f"Length: {result['length'].title()}",
        (
            "Documents: " + ", ".join(result.get("filenames") or [])
            if result.get("scope") == "all"
            else f"Pages: {document['pageCount']}"
        ),
    ):
        _write_line(pdf, _safe_text(line, unicode_ok))
    pdf.ln(3)

    pdf.set_font(family, "B" if family == "Helvetica" else "", 13)
    _write_line(pdf, "Summary", 8)
    pdf.ln(1)
    pdf.set_font(family, size=12)
    summary = result["summary"] or "No summary could be generated."
    _write_line(pdf, _safe_text(summary, unicode_ok))
    pdf.ln(3)

    pdf.set_font(family, "B" if family == "Helvetica" else "", 13)
    _write_line(pdf, "Important takeaways", 8)
    pdf.ln(1)
    pdf.set_font(family, size=12)
    takeaways: List[str] = list(result.get("takeaways") or [])
    if not takeaways:
        takeaways = ["No takeaways were extracted."]
    for item in takeaways:
        _write_line(pdf, _safe_text(f"- {item}", unicode_ok))

    output = pdf.output()
    return bytes(output)
