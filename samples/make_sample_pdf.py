"""Create a small multi-page sample PDF for local testing."""

from pathlib import Path


PAGES = [
    [
        "PDF Summarizer Sample Document",
        "This sample file is used to test upload, preview, extraction, and summarization.",
        "Machine learning projects often begin with messy source documents.",
        "A reliable first step is to confirm that the file is a real PDF and that text can be extracted.",
        "If a file is corrupted, the application should reject it with a clear error.",
    ],
    [
        "Upload and Preview",
        "The user can upload a PDF from a computer and inspect it inside the application.",
        "The interface shows the filename, file size, and total page count.",
        "Page controls make it possible to move forward and backward through the document.",
        "The uploaded file can be removed when the user wants to start over.",
    ],
    [
        "Summarization Goals",
        "The system can generate a short summary, a medium-length summary, or a detailed summary.",
        "A short summary is useful when the reader only needs the main idea.",
        "A medium summary keeps the central argument and a few supporting points.",
        "A detailed summary preserves more of the original structure and evidence.",
    ],
    [
        "Page Selection",
        "Sometimes only one section matters, so the user can summarize a specific page.",
        "The user can also select several pages and ignore the rest of the document.",
        "Entire-document summarization is useful for reports, papers, and long notes.",
        "Important takeaways help the reader remember the key facts after export.",
    ],
    [
        "Results from a Small Study",
        "In a classroom trial with 42 students, average reading time fell by 37% after summaries were introduced.",
        "The same trial found that 18 students preferred a medium summary for exam revision.",
        "Exporting the notes as Markdown made it easier to paste results into a project report in 2026.",
        "These figures are included so the extractor can surface numbers, percentages, and dates.",
    ],
]


def escape_pdf(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def wrap(text: str, width: int = 78) -> list[str]:
    words = text.split()
    lines = []
    current = []
    for word in words:
        trial = " ".join(current + [word])
        if len(trial) <= width:
            current.append(word)
        else:
            if current:
                lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def page_stream(lines: list[str]) -> bytes:
    commands = ["BT", "/F1 16 Tf", "50 740 Td"]
    first = True
    for raw in lines:
        wrapped = wrap(raw) if raw else [""]
        for line in wrapped:
            if first:
                commands.append(f"({escape_pdf(line)}) Tj")
                first = False
            else:
                commands.append("0 -24 Td")
                commands.append(f"({escape_pdf(line)}) Tj")
        commands.append("0 -12 Td")
    commands.append("ET")
    return "\n".join(commands).encode("latin-1")


def build_pdf(pages: list[list[str]]) -> bytes:
    objects = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids = []
    content_ids = []
    for page in pages:
        stream = page_stream(page)
        content_ids.append(add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"))
        page_ids.append(0)

    pages_id = len(objects) + len(pages) + 1
    for index, content_id in enumerate(content_ids):
        page_ids[index] = add(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
                f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
            ).encode("latin-1")
        )

    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    actual_pages_id = add(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1"))
    if actual_pages_id != pages_id:
        raise RuntimeError("Page tree id mismatch")
    catalog_id = add(f"<< /Type /Catalog /Pages {actual_pages_id} 0 R >>".encode("latin-1"))

    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode("latin-1"))
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref_start = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
    output.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_start}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(output)


def main() -> None:
    target = Path(__file__).with_name("sample.pdf")
    target.write_bytes(build_pdf(PAGES))
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
