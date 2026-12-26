# AskPDF

**Live Demo:** [askpdfai.streamlit.app](https://askpdfai.streamlit.app/)

A lightweight Streamlit web app for uploading up to 20 PDFs, previewing them, generating abstractive summaries, and asking grounded questions about one PDF or all uploaded PDFs using a small RAG pipeline.

## Features

- **Multi-PDF workspace** — upload up to 20 PDFs (25 MB each), switch between them, inspect page count/word count/file size, remove individual files, or clear the workspace
- **PDF preview & extraction** — bundled PDF.js canvas viewer with instant page navigation, zoom controls (plus Ctrl/Cmd + scroll), invalid/corrupted PDF detection, and clean text extraction (unwrapping hard line breaks and dropping repeated headers/footers)
- **Flexible summarization** — summarize the whole document, current page, selected pages, or all uploaded PDFs in **short**, **medium**, or **detailed** lengths with takeaways and live progress
- **Single & cross-PDF Q&A (RAG)** — toggle between "This PDF" and "All PDFs" inside the chat drawer, with separate per-session chat histories, left/right messaging bubbles, and auto-scroll
- **Follow-up aware** — rewrites follow-up questions (e.g. "What about the second one?") into standalone queries using recent chat history
- **Grounded answers & citations** — scores retrieval confidence, abstains when support is weak (hiding misleading confidence labels), verifies material numbers against document text, flags conflicting statements across excerpts, and tucks citations cleanly inside each answer bubble (tagged with filename and page in multi-PDF mode)
- **Caching & rate-limit resilience** — exact and semantic caching for answers/retrievals (with index content hashing and conversation scoping), shared embedding cache, and shared RPM/TPM pacing with automatic retries across summarization and Q&A
- **Security & privacy guardrails** — blocks common prompt-injection/jailbreak queries, fences untrusted PDF excerpts, filters generated outputs, and redacts credential-like secrets and configured confidential terms

## Quick Start

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

1. Create a free Gemini API key at [Google AI Studio](https://aistudio.google.com/apikey)
2. Set it in `.env`:

```bash
GEMINI_API_KEY=your_api_key_here
```

3. Run the app:

```bash
streamlit run streamlit_app.py
```

A small multi-page file is included at `samples/sample.pdf` if you want to try AskPDF immediately.

## Project Structure

```text
streamlit_app.py    # Streamlit entrypoint and 3-column workspace
streamlit_ui/       # Modular Streamlit UI (state, sidebar, views, pdf_viewer)
gemini_client.py    # Shared Gemini client, JSON parser, retries, daily-quota handling, and RPM/TPM pacer
summarizer.py       # Single-pass, chunked, and multi-PDF abstractive summarization
rag.py              # Embeddings, retrieval, follow-up rewriting, and grounded Q&A
rag_index.py        # Chunking, vector similarity, and multi-PDF index helpers
rag_history.py      # Conversation history normalization and follow-up detection
quality.py          # Confidence scoring, abstention, claim verification, citations, conflicts
cache.py            # Per-document, library, and shared embedding caches with content hashing
security.py         # Prompt-injection checks, untrusted-data fencing, and secret redaction
storage.py          # Atomic local persistence and TTL cleanup helpers
pdf_utils.py        # PDF validation and text extraction/cleaning
export_utils.py     # TXT and PDF summary export
static/vendor/      # Bundled PDF.js viewer assets (used by streamlit_ui/pdf_viewer.py)
samples/            # Sample multi-page PDF and generator script
tests/              # Pytest unit tests (45 tests)
```

## Tests

```bash
pytest
```

## Limitations

- **Upload limit:** 20 PDFs, 25 MB each.
- **Text-based PDFs only:** Scanned image-only PDFs (without embedded selectable text) are not supported yet.
- **Free-tier pacing:** Multi-PDF summaries and large uploads may take longer because requests are intentionally paced to stay within free-tier quotas.