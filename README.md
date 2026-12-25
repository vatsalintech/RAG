# PDF Summarizer

A lightweight local web app for uploading a PDF, previewing it, extracting text, generating summaries, and asking questions about the document with a small **RAG** pipeline on the **Gemini API**.

The project stays small on purpose. It uses Flask, pypdf, fpdf2, and the official `google-genai` client. It does **not** install PyTorch, Transformers, TensorFlow, or local model weights.

Requires **Python 3.12**.

## Features

- Upload a PDF from your computer
- Preview the PDF and move between pages
- Show filename, file size, and page count
- Remove the uploaded PDF
- Detect invalid or corrupted PDFs
- Extract text from the document
- Summarize the whole file, the current page, or selected pages
- Generate short, medium, and detailed **abstractive** summaries with Gemini
- Automatically chunk long PDFs, summarize each part, then merge into one final summary
- Show progress while a long PDF is being summarized
- Keep the current document and summary after a page refresh
- Retry automatically when Gemini free-tier rate limits are hit
- Show important takeaways
- Copy or download the result as TXT, or export it as PDF
- Ask questions about the uploaded PDF and see the pages used for the answer

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

1. Create a free Gemini API key at [Google AI Studio](https://aistudio.google.com/apikey)
2. Put the key in `.env`:

```bash
GEMINI_API_KEY=your_api_key_here
```

Optional:

```bash
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_EMBED_MODEL=gemini-embedding-001
```

Then run:

```bash
python app.py
```

Open [http://127.0.0.1:5050](http://127.0.0.1:5050).

A small multi-page file is included at `samples/sample.pdf` if you want to try the app immediately.

## Tests

```bash
pytest
```

## How summarization works

1. Extract selectable text from the chosen pages, unwrap hard line breaks, and drop repeated headers and footers
2. If the document is short enough, send it to Gemini in one request
3. If it is long, split it into page chunks, summarize each chunk, then ask Gemini for one final summary
4. Report progress after each chunk so long PDFs stay visible
5. If Gemini returns a free-tier rate-limit error, wait and retry automatically
6. Return connected prose plus takeaways

Default model: `gemini-3.5-flash-lite` because it has a stronger free-tier daily request quota than the larger Flash models.

## How questions work

1. After upload, split the cleaned PDF text into small overlapping chunks
2. Create Gemini embeddings for those chunks and store them locally
3. When you ask a question, retrieve the closest chunks
4. Ask Gemini to answer only from those excerpts and return the page numbers used

This is a light RAG setup. It does not install a local embedding model or a separate vector database.

Uploaded PDFs, the last summary, the question index, and recent chat messages are stored locally in `uploads/` so a browser refresh can restore the session. Saved documents expire after 3 hours unless they are opened again. Override that window with `PDF_SUMMARIZER_TTL_HOURS`.

## Notes

- Upload limit: 25 MB
- Best results come from PDFs that already contain selectable text
- Scanned image-only PDFs cannot be summarized or questioned yet
- Free Gemini quotas can change; check your limits in AI Studio if you hit rate-limit errors
- Do not upload private or sensitive PDFs on the free tier if you are concerned about Google using content to improve products

## Project size

Install only the packages in `requirements.txt`. Avoid adding `torch`, `transformers`, `sentence-transformers`, or model downloads.
