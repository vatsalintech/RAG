"""Desktop-mirrored theme, empty state, preview, summary, and chat drawer views."""

from __future__ import annotations

import base64
import html
from typing import Dict

import streamlit as st

from export_utils import build_export_pdf, build_export_text
from pdf_utils import PdfError
from rag import RagError, ask_document, combine_indices, pages_text
from security import SecurityError, redact_chat_history, redact_pages, redact_result
from streamlit_ui.state import (
    MAX_FILES,
    assistant_history_entry,
    documents,
    ensure_doc_index,
    ingest_uploads,
    session_query_cache,
)
from summarizer import SummarizerError, summarize_library, summarize_pages


def inject_styles() -> None:
    st.markdown(
        """
        <style>
          [data-testid="stAppViewContainer"] {
            background:
              radial-gradient(circle at top left, rgba(196, 92, 38, 0.08), transparent 28%),
              linear-gradient(180deg, #f7f3eb 0%, #f3efe6 100%);
            color: #1c2430;
            font-family: "Avenir Next", "Segoe UI", sans-serif;
          }
          [data-testid="stHeader"] { background: transparent; }
          [data-testid="stSidebarCollapsedControl"] { display: none; }
          .block-container {
            max-width: 1420px;
            padding: 1.25rem 2rem 2.5rem !important;
          }

          /* Topbar brand */
          .askpdf-brand {
            display: flex;
            align-items: center;
            gap: 14px;
            margin-bottom: 1.2rem;
          }
          .askpdf-mark {
            width: 48px;
            height: 48px;
            border-radius: 16px;
            display: grid;
            place-items: center;
            background: #1f4e5f;
            color: #ffffff;
            font-family: "Iowan Old Style", Georgia, serif;
            font-weight: 700;
            font-size: 1.1rem;
            letter-spacing: 0.04em;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.08);
            flex-shrink: 0;
          }
          .askpdf-brand h1 {
            margin: 0;
            font-family: "Iowan Old Style", Georgia, serif;
            font-size: 1.7rem;
            line-height: 1.15;
            color: #1c2430;
          }
          .askpdf-brand p {
            margin: 4px 0 0;
            color: #5d6876;
            font-size: 0.96rem;
          }

          /* White editorial cards matching .panel */
          [data-testid="stVerticalBlockBorderWrapper"] {
            background: #fffdf8 !important;
            border: 1px solid #d8d0c2 !important;
            border-radius: 18px !important;
            padding: 0.35rem 0.45rem !important;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.08) !important;
          }
          .askpdf-panel-title {
            margin: 0 0 0.4rem 0;
            font-family: "Iowan Old Style", Georgia, serif;
            font-size: 1.25rem;
            color: #1c2430;
          }
          .askpdf-panel-count {
            text-align: right;
            color: #5d6876;
            font-size: 0.9rem;
            padding-top: 0.25rem;
          }

          /* Empty state dropzone & feature grid */
          .askpdf-dropzone-head {
            text-align: center;
            background: #fffdf8;
            border: 2px dashed #c8bdaa;
            border-radius: 26px;
            padding: 36px 24px 20px;
            max-width: 780px;
            margin: 18px auto 0;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.08);
          }
          .askpdf-drop-badge {
            width: 66px;
            height: 66px;
            margin: 0 auto 14px;
            border-radius: 20px;
            display: grid;
            place-items: center;
            background: rgba(196, 92, 38, 0.12);
            color: #c45c26;
            font-weight: 700;
            letter-spacing: 0.08em;
          }
          .askpdf-dropzone-head h2 {
            margin: 0 0 6px;
            font-family: "Iowan Old Style", Georgia, serif;
            font-size: 1.75rem;
            color: #1c2430;
          }
          .askpdf-dropzone-head p {
            margin: 0;
            color: #5d6876;
          }
          .askpdf-drop-hint {
            margin-top: 12px !important;
            font-size: 0.88rem;
          }
          .askpdf-feature-card {
            background: #fffdf8;
            border: 1px solid #d8d0c2;
            border-radius: 18px;
            padding: 18px 20px;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.06);
            height: 100%;
          }
          .askpdf-feature-card h3 {
            margin: 0 0 6px;
            font-family: "Iowan Old Style", Georgia, serif;
            font-size: 1.08rem;
            color: #1c2430;
          }
          .askpdf-feature-card p {
            margin: 0;
            color: #5d6876;
            font-size: 0.93rem;
            line-height: 1.5;
          }

          /* Buttons */
          button[kind="primary"] {
            background: #1f4e5f !important;
            border-color: #1f4e5f !important;
            color: #ffffff !important;
            border-radius: 12px !important;
          }
          button[kind="secondary"] {
            background: #ffffff !important;
            border: 1px solid #d8d0c2 !important;
            color: #1c2430 !important;
            border-radius: 12px !important;
          }
          .askpdf-primary-btn button[kind="primary"] {
            background: #c45c26 !important;
            border-color: #c45c26 !important;
            color: #ffffff !important;
          }
          .askpdf-doc-info {
            background: #f7f3eb;
            border: 1px solid #d8d0c2;
            border-radius: 10px;
            padding: 8px 12px;
            margin: 2px 0 8px;
            font-size: 0.85rem;
          }
          .askpdf-doc-info div {
            display: flex;
            justify-content: space-between;
            padding: 2px 0;
          }
          .askpdf-doc-info span { color: #5d6876; }

          /* Summary & chat */
          .askpdf-meta {
            color: #5d6876;
            font-size: 0.9rem;
            margin: 0.15rem 0 0.75rem;
          }
          .askpdf-summary-text {
            line-height: 1.65;
            font-size: 1rem;
            color: #1c2430;
            margin-bottom: 1rem;
          }
          .askpdf-msg-user {
            background: #efe7d8;
            border-radius: 14px;
            padding: 10px 12px;
            margin-bottom: 8px;
            line-height: 1.5;
          }
          .askpdf-msg-assistant {
            background: #f7f3eb;
            border-radius: 14px;
            padding: 10px 12px;
            margin-bottom: 6px;
            line-height: 1.5;
          }
          .askpdf-cite {
            color: #5d6876;
            font-size: 0.84rem;
            margin: 0.25rem 0;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state() -> None:
    st.markdown(
        """
        <div class="askpdf-dropzone-head">
          <div class="askpdf-drop-badge">PDF</div>
          <h2>Drop PDFs here</h2>
          <p>or click below to choose files from your computer</p>
          <p class="askpdf-drop-hint">PDF only · up to 20 files · 25 MB each · text-based files work best</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    _, mid, _ = st.columns([1.2, 2.6, 1.2])
    with mid:
        uploaded = st.file_uploader(
            f"Choose PDFs (up to {MAX_FILES})",
            type=["pdf"],
            accept_multiple_files=True,
            label_visibility="collapsed",
            key=f"empty_uploader_{st.session_state['uploader_key']}",
        )
        if uploaded:
            before = len(st.session_state["doc_order"])
            ingest_uploads(uploaded)
            if len(st.session_state["doc_order"]) > before:
                st.rerun()

    st.write("")
    c1, c2, c3 = st.columns(3, gap="medium")
    cards = (
        (c1, "Preview and pages", "Upload several PDFs, switch between them, and move through every page."),
        (c2, "Three summary lengths", "Generate short, medium, or detailed summaries of a page, a selection, the whole file or all the uploaded PDFs."),
        (c3, "Takeaways, questions, and export", "Keep the important points, ask questions about the PDF or download the summary."),
    )
    for col, title, desc in cards:
        col.markdown(
            f'<div class="askpdf-feature-card"><h3>{html.escape(title)}</h3><p>{html.escape(desc)}</p></div>',
            unsafe_allow_html=True,
        )


def render_preview_column(active: Dict) -> None:
    with st.container(border=True):
        page_count = active["pageCount"]
        current_page = min(max(int(st.session_state.get("preview_page", 1)), 1), page_count)

        h_left, h_prev, h_num, h_tot, h_next = st.columns([2.2, 1.1, 0.9, 0.65, 0.9], gap="small")
        h_left.markdown('<h2 class="askpdf-panel-title">Preview</h2>', unsafe_allow_html=True)
        if h_prev.button("Previous", disabled=current_page <= 1, use_container_width=True):
            st.session_state["preview_page"] = current_page - 1
            st.rerun()
        chosen = h_num.number_input(
            "Page",
            min_value=1,
            max_value=page_count,
            value=current_page,
            step=1,
            label_visibility="collapsed",
        )
        if int(chosen) != current_page:
            st.session_state["preview_page"] = int(chosen)
            st.rerun()
        h_tot.markdown(
            f'<div class="askpdf-panel-count" style="text-align:left;">/ {page_count}</div>',
            unsafe_allow_html=True,
        )
        if h_next.button("Next", disabled=current_page >= page_count, use_container_width=True):
            st.session_state["preview_page"] = current_page + 1
            st.rerun()

        if hasattr(st, "pdf"):
            try:
                st.pdf(active["bytes"])
            except Exception:
                _render_iframe_preview(active["bytes"], current_page)
        else:
            _render_iframe_preview(active["bytes"], current_page)

        safe_pages = redact_pages(active["pages"])
        page_entry = next((p for p in safe_pages if p["page"] == current_page), None)
        with st.expander("Extracted text for this page", expanded=False):
            st.text((page_entry or {}).get("text") or "No selectable text found on this page.")


def _render_iframe_preview(pdf_bytes: bytes, page: int) -> None:
    if len(pdf_bytes) <= 4 * 1024 * 1024:
        b64 = base64.b64encode(pdf_bytes).decode("ascii")
        st.markdown(
            f'<iframe src="data:application/pdf;base64,{b64}#page={page}" '
            'width="100%" height="580" style="border:1px solid #d8d0c2;border-radius:12px;background:#f7f1e6;"></iframe>',
            unsafe_allow_html=True,
        )
    else:
        st.info("PDF preview is too large to embed inline; open the extracted text below.")


def _run_pending_summary() -> None:
    job = st.session_state.pop("pending_summary", None)
    if not job:
        return
    doc = st.session_state["docs"].get(job["doc_id"])
    if not doc:
        return
    progress_bar = st.progress(0, text="Starting summary…")

    def on_progress(update: Dict) -> None:
        current = int(update.get("current") or 0)
        total = max(int(update.get("total") or 1), 1)
        progress_bar.progress(min(max(current / total, 0.0), 1.0), text=str(update.get("message") or "Summarizing…"))

    try:
        if job["scope"] == "all":
            result = summarize_library(documents(), length=job["length"], progress=on_progress)
        else:
            result = summarize_pages(doc["pages"], job["pages"], length=job["length"], progress=on_progress)
        if not result.get("summary"):
            raise PdfError("Not enough readable text was found to build a summary.")
        payload = {
            "scope": job["scope"],
            "pages": job["pages"],
            "length": job["length"],
            **result,
        }
        doc["lastResult"] = payload
        if job["scope"] == "all":
            st.session_state["library_result"] = payload
        progress_bar.empty()
    except (SummarizerError, PdfError, SecurityError) as exc:
        progress_bar.empty()
        st.error(exc.message)
    except Exception:
        progress_bar.empty()
        st.error("Summary generation failed. Please try again.")


def render_results_column(active: Dict) -> None:
    with st.container(border=True):
        if st.session_state.get("chat_open"):
            _render_chat_drawer(active)
            return

        _run_pending_summary()
        st.markdown('<div class="askpdf-primary-btn">', unsafe_allow_html=True)
        if st.button("Ask this PDF", key="open_chat_btn", type="primary"):
            st.session_state["chat_open"] = True
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

        result = redact_result(active.get("lastResult") or st.session_state.get("library_result"))
        export_doc = {"filename": active["filename"], "pageCount": active["pageCount"]}
        stem = "all-pdfs" if (result and result.get("scope") == "all") else active["filename"].rsplit(".", 1)[0]

        h_title, h_txt, h_pdf = st.columns([1.8, 1.2, 1.2], gap="small")
        h_title.markdown('<h2 class="askpdf-panel-title">Summary</h2>', unsafe_allow_html=True)
        h_txt.download_button(
            "Download TXT",
            data=build_export_text(export_doc, result).encode("utf-8") if result else b"",
            file_name=f"{stem}-summary.txt",
            mime="text/plain",
            disabled=not result,
            use_container_width=True,
        )
        h_pdf.download_button(
            "Export as PDF",
            data=build_export_pdf(export_doc, result) if result else b"",
            file_name=f"{stem}-summary.pdf",
            mime="application/pdf",
            disabled=not result,
            use_container_width=True,
        )

        if not result:
            st.markdown('<p class="askpdf-meta">Generate a summary to see results here.</p>', unsafe_allow_html=True)
            return

        scope_val = result.get("scope", "document")
        if scope_val == "all":
            scope_label = "all uploaded PDFs"
        elif scope_val == "document":
            scope_label = "this document"
        elif scope_val == "page":
            scope_label = f"page {result['pages'][0]}"
        else:
            scope_label = f"pages {', '.join(str(p) for p in result.get('pages') or [])}"

        mode_label = f" · chunked ({result.get('chunkCount')} parts)" if result.get("mode") == "chunked" else ""
        words_label = f" · {result['generatedWordCount']} words" if result.get("generatedWordCount") else ""
        st.markdown(
            f'<div class="askpdf-meta">{html.escape(result["length"])} summary of {html.escape(scope_label)} '
            f'· Gemini{html.escape(mode_label)}{html.escape(words_label)}</div>',
            unsafe_allow_html=True,
        )
        escaped_summary = html.escape(result["summary"]).replace("\n", "<br>")
        st.markdown(f'<div class="askpdf-summary-text">{escaped_summary}</div>', unsafe_allow_html=True)

        takeaways = result.get("takeaways") or []
        if takeaways:
            st.markdown("### Important takeaways")
            for item in takeaways:
                st.markdown(f"- {item}")


def _render_chat_drawer(active: Dict) -> None:
    docs = documents()
    scope = st.session_state["chat_scope"]
    history = st.session_state["library_chat_history"] if scope == "all" else active["chatHistory"]

    h_title, h_clear, h_close = st.columns([2.6, 1, 1], gap="small")
    heading = "Ask all PDFs" if scope == "all" else "Ask this PDF"
    h_title.markdown(f'<h2 class="askpdf-panel-title">{heading}</h2>', unsafe_allow_html=True)
    if h_clear.button("Clear", key="clear_chat_btn", disabled=not history, use_container_width=True):
        if scope == "all":
            st.session_state["library_chat_history"] = []
        else:
            active["chatHistory"] = []
        st.rerun()
    if h_close.button("Close", key="close_chat_btn", use_container_width=True):
        st.session_state["chat_open"] = False
        st.rerun()

    if scope == "all":
        ready_count = sum(1 for doc in docs if doc.get("ragStatus") == "ready" and doc.get("index"))
        st.markdown(
            f'<p class="askpdf-meta">Searching {len(docs)} uploaded PDFs ({ready_count} ready)</p>',
            unsafe_allow_html=True,
        )
    else:
        status = active.get("ragStatus") or "pending"
        msg = "Ready for questions" if status == "ready" else "Indexes automatically on your first question"
        st.markdown(f'<p class="askpdf-meta">{msg}</p>', unsafe_allow_html=True)

    t_doc, t_all = st.columns(2, gap="small")
    if t_doc.button("This PDF", key="chat_scope_doc", type="primary" if scope == "document" else "secondary", use_container_width=True):
        st.session_state["chat_scope"] = "document"
        st.rerun()
    if t_all.button("All PDFs", key="chat_scope_all", type="primary" if scope == "all" else "secondary", use_container_width=True):
        st.session_state["chat_scope"] = "all"
        st.rerun()

    chat_box = st.container(height=420, border=False)
    with chat_box:
        redacted_history = redact_chat_history(history)
        if not redacted_history:
            empty_msg = "Ask a question across all uploaded PDFs." if scope == "all" else "Ask a question about the selected PDF."
            st.markdown(f'<p class="askpdf-meta">{empty_msg}</p>', unsafe_allow_html=True)
        for item in redacted_history:
            text_html = html.escape(str(item.get("text") or "")).replace("\n", "<br>")
            if item.get("role") == "user":
                st.markdown(f'<div class="askpdf-msg-user">{text_html}</div>', unsafe_allow_html=True)
                continue
            st.markdown(f'<div class="askpdf-msg-assistant">{text_html}</div>', unsafe_allow_html=True)
            citations = item.get("citations") or []
            sources = item.get("sources") or []
            files = list(
                dict.fromkeys(
                    [c.get("filename") for c in citations if c.get("filename")]
                    or [s.get("filename") for s in sources if s.get("filename")]
                )
            )
            is_multi = item.get("scope") == "all" or len(files) > 1
            loc_meta = (
                ", ".join(files)
                if is_multi and files
                else (f"Pages {', '.join(str(p) for p in item['pages'])}" if item.get("pages") else "")
            )
            conf_label = (item.get("confidence") or {}).get("label")
            conf_meta = f"Confidence: {conf_label}" if conf_label else ""
            meta = " · ".join(part for part in (loc_meta, conf_meta) if part)
            if meta:
                st.markdown(f'<p class="askpdf-cite">{html.escape(meta)}</p>', unsafe_allow_html=True)
            if citations:
                with st.expander(f"Show citations ({len(citations)})", expanded=False):
                    for cite in citations:
                        label = f"{cite['filename']} · p. {cite.get('page')}" if cite.get("filename") else f"p. {cite.get('page')}"
                        st.markdown(
                            f'<p class="askpdf-cite"><strong>{html.escape(label)}:</strong> '
                            f'{html.escape(str(cite.get("quote") or ""))}</p>',
                            unsafe_allow_html=True,
                        )
            for conflict in item.get("contradictions") or []:
                st.warning(f"Conflict: {conflict.get('detail') or ''}")

    placeholder = "Ask a question across all uploaded PDFs" if scope == "all" else "Ask a question about this PDF"
    with st.form("ask_form", clear_on_submit=True):
        f_in, f_btn = st.columns([4, 1.1], gap="small")
        question = f_in.text_input("Question", placeholder=placeholder, label_visibility="collapsed", max_chars=1000)
        st.markdown('<div class="askpdf-primary-btn">', unsafe_allow_html=True)
        submitted = f_btn.form_submit_button("Ask", type="primary", use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)
    if submitted and question and question.strip():
        _handle_question(active, question.strip(), scope)


def _handle_question(active: Dict, cleaned: str, scope: str) -> None:
    docs = documents()
    try:
        if scope == "all":
            unindexed = [doc for doc in docs if not (doc.get("ragStatus") == "ready" and doc.get("index"))]
            if unindexed:
                with st.spinner(f"Indexing {len(unindexed)} PDF(s) for questions…"):
                    for doc in unindexed:
                        ensure_doc_index(doc)
            ready_docs = [doc for doc in docs if doc.get("ragStatus") == "ready" and doc.get("index")]
            if not ready_docs:
                raise RagError("None of the uploaded PDFs could be indexed for questions.", 503)
            combined_index = combine_indices(ready_docs)
            combined_text = "\n".join(pages_text(doc.get("pages") or []) for doc in ready_docs)
            cache = session_query_cache(st.session_state.get("library_query_cache"), combined_index)
            with st.spinner("Looking through all PDFs…"):
                result = ask_document(
                    combined_index,
                    cleaned,
                    cache=cache,
                    history=st.session_state["library_chat_history"],
                    document_text=combined_text,
                    scope="all",
                )
            st.session_state["library_query_cache"] = cache
            updated = list(st.session_state["library_chat_history"])
            updated.append({"role": "user", "text": cleaned, "scope": "all"})
            updated.append(assistant_history_entry(result))
            st.session_state["library_chat_history"] = updated[-20:]
        else:
            if not (active.get("ragStatus") == "ready" and active.get("index")):
                with st.spinner(f"Indexing {active['filename']} for questions…"):
                    if not ensure_doc_index(active):
                        raise RagError(active.get("ragError") or "This PDF is not ready for questions.", 503)
            cache = session_query_cache(active.get("queryCache"), active["index"])
            with st.spinner("Looking through this PDF…"):
                result = ask_document(
                    active["index"],
                    cleaned,
                    cache=cache,
                    history=active["chatHistory"],
                    document_text=pages_text(active.get("pages") or []),
                    scope="document",
                )
            active["queryCache"] = cache
            updated = list(active["chatHistory"])
            updated.append({"role": "user", "text": cleaned, "scope": "document"})
            updated.append(assistant_history_entry(result))
            active["chatHistory"] = updated[-20:]
        st.rerun()
    except (RagError, SecurityError) as exc:
        st.error(exc.message)
    except Exception:
        st.error("Could not answer this question right now. Please try again.")
