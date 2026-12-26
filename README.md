# AskPDF

A lightweight local web app for uploading up to 20 PDFs, previewing them, generating abstractive summaries, and asking grounded questions about **one PDF or all uploaded PDFs** using a small **RAG** pipeline on the **Gemini API**.

AskPDF stays small on purpose: Flask, pypdf, fpdf2, and the official `google-genai` client — **no PyTorch, Transformers, TensorFlow, separate vector database, or local model weights**.

Requires **Python 3.12**.

## Features

- **Multi-PDF library** — upload up to 20 PDFs (25 MB each), switch between them, inspect page count/word count/file size, remove individual files, or clear the workspace
- **PDF preview & extraction** — page navigation, zoom controls (plus keyboard shortcuts and pinch/scroll zoom), invalid/corrupted PDF detection, and clean text extraction (unwrapping hard line breaks and dropping repeated headers/footers)
- **Flexible summarization** — summarize the whole document, current page, selected pages, or all uploaded PDFs in **short**, **medium**, or **detailed** lengths with takeaways
- **Long-document chunking & progress** — automatically chunks large PDFs, summarizes parts, merges into one final summary, and shows live progress
- **Single & cross-PDF Q&A (RAG)** — switch between **This PDF** and **All PDFs** inside the chat drawer, with separate persistent chat histories for each mode
- **Follow-up aware** — rewrites follow-up questions (e.g. "What about the second one?") into standalone queries using recent chat history
- **Grounded answers & citations** — scores retrieval confidence, abstains when support is weak, verifies material numbers against document text, flags conflicting statements across excerpts, and hides citations until toggled (tagged with filename and page in multi-PDF mode)
- **Caching & rate-limit resilience** — exact and semantic caching for answers/retrievals (with index content hashing and conversation scoping), shared embedding cache, and shared RPM/TPM pacing with automatic retries across summarization and Q&A
- **Security & privacy guardrails** — blocks common prompt-injection/jailbreak queries, fences untrusted PDF excerpts, filters generated outputs, and redacts credential-like secrets and configured confidential terms
- **Export & persistence** — copy summaries or export as TXT/PDF; local session state survives browser refreshes and expires automatically after 3 hours of inactivity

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
# Flask web app (http://127.0.0.1:5050)
python app.py

# Or Streamlit UI
streamlit run streamlit_app.py
```

A small multi-page file is included at `samples/sample.pdf` if you want to try AskPDF immediately.

## Deploy on Streamlit Community Cloud

AskPDF includes `streamlit_app.py`, `.streamlit/config.toml`, and `.streamlit/secrets.toml.example` so you can deploy straight from GitHub on Streamlit Community Cloud with **per-session isolated state** (each visitor's uploaded PDFs, caches, and chat history stay separate in `st.session_state`).

1. Push this repository to GitHub (make sure `.env` and `.streamlit/secrets.toml` are not committed).
2. In [Streamlit Community Cloud](https://share.streamlit.io/), click **New app** and select this repo and branch.
3. Set **Main file path** to `streamlit_app.py`.
4. Open **Advanced settings → Secrets** and paste:

```toml
GEMINI_API_KEY = "your_api_key_here"
```

5. Click **Deploy**.

> Note: Uploaded PDFs are indexed on demand in Streamlit when you ask a question so multi-file uploads stay fast and don't burn free-tier Gemini quota unnecessarily.

## Configuration

All variables are optional except `GEMINI_API_KEY` (or `GOOGLE_API_KEY`).

| Variable | Default | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | — | Gemini API key from Google AI Studio |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Chat/summarization model (chosen for stronger free-tier daily quota) |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Embedding model used to index PDF chunks for Q&A |
| `GEMINI_FREE_TIER_RPM` | `12` | Max requests per minute enforced by the shared pacer |
| `GEMINI_FREE_TIER_TPM` | `200000` | Max estimated tokens per minute enforced by the shared pacer |
| `ASKPDF_CONFIDENTIAL_TERMS` | — | Comma-separated terms to redact from inputs, outputs, and exports |
| `ASKPDF_TTL_HOURS` | `3` | Hours before inactive local uploads expire and are cleaned up |
| `ASKPDF_STORE` | `uploads/` | Local directory for uploaded PDFs, indexes, caches, and chat history |
| `PORT` | `5050` | Port for the local Flask server |

## How It Works

### Summarization
1. Extracts selectable text from the chosen pages, unwraps hard line breaks, and removes repeated headers/footers.
2. Short documents are summarized in one Gemini request; longer ones are split into page chunks, summarized individually, and merged into one final summary.
3. **All PDFs** mode combines text directly when small enough; otherwise it summarizes each file first and merges the briefs.
4. Returns connected prose plus important takeaways, updating progress after each chunk or file.

### Questions & RAG
1. After upload, splits cleaned PDF text into overlapping chunks, creates Gemini embeddings, and stores the index locally.
2. In **This PDF** mode, searches the selected document's index (`top_k = 4`). In **All PDFs** mode, merges ready document indexes tagged with `docId` and `filename` (`top_k = 6`).
3. Rewrites follow-up questions using recent chat history before retrieval.
4. Generates an answer grounded only in retrieved excerpts, scores retrieval confidence, abstains when support is weak, verifies material numbers against document text, attaches supporting citations (filename + page when searching multiple PDFs), and flags conflicting statements.
5. Reuses cached answers and retrievals for repeated or semantically similar questions. Cache keys include the model names, chunk count, and a SHA-256 content hash (`indexHash`) of chunk ownership, page numbers, and text so stale entries invalidate automatically when documents change or are removed. Embeddings are also cached so identical text is never embedded twice.

### Shared Gemini Client & Safety
- **Shared Gemini plumbing (`gemini_client.py`)** — summarization, embeddings, follow-up rewriting, and Q&A all share one client helper, RPM/TPM pacer, daily-quota detection, and retry/backoff logic.
- **Safety checks (`security.py`)** — user questions are screened for prompt-injection/jailbreak attempts, retrieved excerpts are scanned for instruction-like text and fenced as untrusted data, generated outputs are filtered, and credential-like secrets (plus `ASKPDF_CONFIDENTIAL_TERMS`) are redacted from model inputs, answers, summaries, source snippets, citations, chat history, and exports.

> These safety checks are practical heuristics, not full enterprise DLP. Avoid uploading sensitive or private PDFs on the free tier if you are concerned about Google using content to improve products.

## Project Structure

```text
app.py              # Flask routes, background jobs, and library state
app_helpers.py      # Flask payload shaping, validation, and JSON helpers
streamlit_app.py    # Streamlit Community Cloud entrypoint
streamlit_ui/       # Modular Streamlit UI (state, sidebar, views)
gemini_client.py    # Shared Gemini client, retries, daily-quota handling, and RPM/TPM pacer
summarizer.py       # Single-pass, chunked, and multi-PDF abstractive summarization
rag.py              # Embeddings, retrieval, follow-up rewriting, and grounded Q&A
rag_index.py        # Chunking, vector similarity, and multi-PDF index helpers
rag_history.py      # Conversation history normalization and follow-up detection
quality.py          # Confidence scoring, abstention, claim verification, citations, conflicts
cache.py            # Per-document, library, and shared embedding caches with content hashing
security.py         # Prompt-injection checks, untrusted-data fencing, and secret redaction
storage.py          # Atomic local persistence and TTL cleanup
pdf_utils.py        # PDF validation and text extraction/cleaning
export_utils.py     # TXT and PDF summary export
templates/          # HTML UI
static/js/          # Modular frontend JS (state, chat, viewer, app)
static/css/         # Styles
static/vendor/      # Bundled PDF.js viewer assets
samples/            # Sample multi-page PDF and generator script
tests/              # Pytest unit and API tests (57 tests)
```

## Tests

```bash
pytest
```

## Limitations & Notes

- **Upload limit:** 20 PDFs, 25 MB each.
- **Text-based PDFs only:** Scanned image-only PDFs (without embedded selectable text) are not supported yet.
- **Preview scope:** Previewing shows the selected PDF; summaries and Q&A both support **This PDF** and **All PDFs**.
- **Free-tier pacing:** Multi-PDF summaries and large uploads may take longer because requests are intentionally paced to stay within free-tier quotas.
- **Local storage:** Uploaded PDFs, summaries, indexes, caches, and recent chat history (`library-chat.json`, `library-cache.json`, `library-summary.json`, and per-document folders) live under `uploads/` and expire after `ASKPDF_TTL_HOURS`.
- **Keep dependencies minimal:** Install only the packages in `requirements.txt` and avoid adding `torch`, `transformers`, `sentence-transformers`, or local model downloads.
