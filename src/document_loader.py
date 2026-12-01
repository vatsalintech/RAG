import re
from pathlib import Path
from typing import List, Dict, Any
from dataclasses import dataclass


@dataclass
class DocumentChunk:
    doc_id: str
    chunk_id: str
    content: str
    metadata: Dict[str, Any]


class DocumentLoader:
    """Loads and chunks corporate markdown documents with metadata extraction."""

    def __init__(self, docs_dir: Path):
        self.docs_dir = docs_dir

    def load_documents(self) -> List[DocumentChunk]:
        all_chunks: List[DocumentChunk] = []
        md_files = sorted(list(self.docs_dir.glob("*.md")))

        for file_path in md_files:
            chunks = self._process_file(file_path)
            all_chunks.extend(chunks)

        return all_chunks

    def _process_file(self, file_path: Path) -> List[DocumentChunk]:
        with open(file_path, "r", encoding="utf-8") as f:
            raw_text = f.read()

        filename = file_path.name
        metadata = self._extract_metadata(raw_text, filename)
        sections = self._split_into_sections(raw_text)

        chunks: List[DocumentChunk] = []
        for idx, section in enumerate(sections):
            chunk_content = section.strip()
            if not chunk_content:
                continue

            chunk_id = f"{file_path.stem}_chunk_{idx}"
            chunk_metadata = {
                **metadata,
                "filename": filename,
                "chunk_index": idx,
                "doc_stem": file_path.stem
            }
            chunks.append(DocumentChunk(
                doc_id=file_path.stem,
                chunk_id=chunk_id,
                content=chunk_content,
                metadata=chunk_metadata
            ))

        return chunks

    def _extract_metadata(self, text: str, filename: str) -> Dict[str, Any]:
        """Extracts classification, department, and title from markdown header."""
        meta: Dict[str, Any] = {
            "classification": "Internal",
            "department": "General",
            "title": filename
        }

        # Title from first H1
        title_match = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        if title_match:
            meta["title"] = title_match.group(1).strip()

        # Classification
        class_match = re.search(r"\*\*Classification:\*\*\s*(.+)$", text, re.MULTILINE)
        if class_match:
            meta["classification"] = class_match.group(1).strip()

        # Department / Owner
        dept_match = re.search(r"\*\*(?:Department|Owner|Maintained By):\*\*\s*(.+)$", text, re.MULTILINE)
        if dept_match:
            meta["department"] = dept_match.group(1).strip()

        # Infer department prefix if not matched
        if filename.startswith("hr_"):
            meta["department"] = "Human Resources"
        elif filename.startswith("fin_"):
            meta["department"] = "Finance"
        elif filename.startswith("eng_"):
            meta["department"] = "Engineering"
        elif filename.startswith("legal_"):
            meta["department"] = "Legal"
        elif filename.startswith("exec_"):
            meta["department"] = "Executive"
        elif filename.startswith("ops_"):
            meta["department"] = "Operations"

        return meta

    def _split_into_sections(self, text: str) -> List[str]:
        """Splits markdown by ## headers or paragraphs to maintain contextual coherence."""
        # Split on markdown H2 headers (## ) while keeping the headers
        sections = re.split(r"(?=\n##\s+)", text)
        clean_sections: List[str] = []

        for sec in sections:
            sec_clean = sec.strip()
            if len(sec_clean) > 1200:
                # If a section is very long, sub-split by paragraphs
                paragraphs = sec_clean.split("\n\n")
                current_chunk = []
                current_len = 0
                for p in paragraphs:
                    if current_len + len(p) > 900 and current_chunk:
                        clean_sections.append("\n\n".join(current_chunk))
                        current_chunk = [p]
                        current_len = len(p)
                    else:
                        current_chunk.append(p)
                        current_len += len(p)
                if current_chunk:
                    clean_sections.append("\n\n".join(current_chunk))
            else:
                if sec_clean:
                    clean_sections.append(sec_clean)

        return clean_sections
