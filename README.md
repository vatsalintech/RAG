# PDF Summarizer

A lightweight local web app for uploading up to 20 PDFs, previewing them, extracting text, generating summaries, and asking questions about the selected document with a small **RAG** pipeline on the **Gemini API**.

The project stays small on purpose. It uses Flask, pypdf, fpdf2, and the official `google-genai` client. It does **not** install PyTorch, Transformers, TensorFlow, or local model weights.

Requires **Python 3.12**.

## Features

- Upload up to 20 PDFs from your computer
- Switch between uploaded PDFs
- Preview the selected PDF, move between pages, and zoom in or out
- Show filename in the Documents list, with file size, page count, and extracted words behind an info button
- Remove one PDF with the trash icon, or clear the whole set
- Detect invalid or corrupted PDFs
- Extract text from the document
- Summarize the whole file, the current page, selected pages, or all uploaded PDFs together
- Generate short, medium, and detailed **abstractive** summaries with Gemini
- Automatically chunk long PDFs, summarize each part, then merge into one final summary
- Show progress while a long PDF is being summarized
- Keep the current document and summary after a page refresh
- Pace Gemini requests and retry automatically when free-tier rate limits are hit
- Show important takeaways
- Copy or download the result as TXT, or export it as PDF
- Open a chat panel to ask questions about the selected PDF, then clear the conversation when needed
- Keep answers grounded in retrieved PDF excerpts, with citations hidden until requested, plus confidence and abstention when support is weak
- Reuse cached answers, retrievals, and embeddings for repeated or similar questions
- Block common prompt-injection and jailbreak questions
- Scan retrieved PDF excerpts for hidden instruction-like text
- Filter generated answers and summaries, and redact credential-like secrets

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
PDF_SUMMARIZER_CONFIDENTIAL_TERMS=Project Nightingale,internal-codename
GEMINI_FREE_TIER_RPM=12
GEMINI_FREE_TIER_TPM=200000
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
4. If you choose all uploaded PDFs, combine their text when it is small enough; otherwise summarize each file, then merge those briefs into one summary
5. Report progress after each chunk or file so long jobs stay visible
6. Space Gemini requests to stay under typical free-tier per-minute limits, and wait/retry if a rate-limit error still occurs
7. Return connected prose plus takeaways

Default model: `gemini-3.5-flash-lite` because it has a stronger free-tier daily request quota than the larger Flash models.

## How questions work

1. After upload, split the cleaned PDF text into small overlapping chunks
2. Create Gemini embeddings for those chunks and store them locally
3. When you ask a follow-up, rewrite it into a standalone question using recent chat history, then retrieve the closest chunks
4. Ask Gemini to answer only from those excerpts, using the conversation to understand references such as "the second one"
5. Score retrieval confidence, abstain if support is weak, verify material numbers against the full PDF text, keep citations that actually support the answer, and flag conflicting statements in the same PDF

This is a light RAG setup. It does not install a local embedding model or a separate vector database.

Repeated questions reuse saved answers. Similar questions can reuse an earlier answer or retrieved excerpts. Follow-up questions are cached with the recent chat history so "What about the second one?" does not reuse an answer from a different conversation. Embeddings are stored so the same text is not embedded twice. A document's question cache is cleared when that PDF is removed, expires, or is reindexed.

## Safety checks

1. User questions are scanned for jailbreak and prompt-injection attempts before retrieval
2. Retrieved PDF excerpts are scanned for instruction-like text and treated as untrusted data
3. Generated answers and summaries are filtered before they are returned
4. Credential-like secrets are redacted from model inputs, answers, summaries, source snippets, extracted text, chat history, and exports

These checks are practical heuristics. They catch common attacks, not every possible wording.

Full company data-loss prevention is not possible in this app by default. The PDF you upload is the document you asked to summarize or question, so ordinary facts from that file are allowed in answers. The app can redact passwords, API keys, tokens, and any confidential terms you list in `PDF_SUMMARIZER_CONFIDENTIAL_TERMS`.

Uploaded PDFs, the last summary, the question index, and recent chat messages are stored locally in `uploads/` so a browser refresh can restore the session. Saved documents expire after 3 hours unless they are opened again. Override that window with `PDF_SUMMARIZER_TTL_HOURS`.

## Notes

- Upload limit: 20 PDFs, 25 MB each
- Preview and questions work on the selected PDF
- Summaries can cover the selected PDF or all uploaded PDFs together
- Q&A currently searches the selected PDF, not all uploaded files at once
- Combined summaries can take longer because Gemini requests are paced for the free tier
- Best results come from PDFs that already contain selectable text
- Scanned image-only PDFs cannot be summarized or questioned yet
- Free Gemini quotas can change; check your limits in AI Studio if you hit rate-limit errors
- Do not upload private or sensitive PDFs on the free tier if you are concerned about Google using content to improve products

## Project size

Install only the packages in `requirements.txt`. Avoid adding `torch`, `transformers`, `sentence-transformers`, or model downloads.
