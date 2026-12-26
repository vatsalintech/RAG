"""Desktop-exact CSS theme, empty state, preview, summary, and chat drawer."""

from __future__ import annotations

import html
import json
from typing import Dict

import streamlit as st
import streamlit.components.v1 as components

from export_utils import build_export_pdf, build_export_text
from pdf_utils import PdfError
from rag import RagError, ask_document, combine_indices, pages_text
from security import SecurityError, redact_chat_history, redact_pages, redact_result
from streamlit_ui.pdf_viewer import render_pdf_canvas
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
            max-width: 1440px !important;
            padding: 2.8rem 1.5rem 2rem !important;
          }
          [data-testid="stColumn"] { min-width: 0 !important; }
          [data-testid="stHorizontalBlock"] { gap: 0.85rem !important; }

          /* Topbar brand */
          .askpdf-brand {
            display: flex;
            align-items: center;
            gap: 14px;
            margin-bottom: 1rem;
          }
          .askpdf-mark {
            width: 52px;
            height: 52px;
            border-radius: 16px;
            display: grid;
            place-items: center;
            background: #1f4e5f;
            color: #ffffff;
            font-family: "Iowan Old Style", Palatino, Georgia, serif;
            font-weight: 700;
            font-size: 1.1rem;
            letter-spacing: 0.04em;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.08);
            flex-shrink: 0;
          }
          .askpdf-brand h1 {
            margin: 0 !important;
            padding: 0 !important;
            font-family: "Iowan Old Style", Palatino, Georgia, serif;
            font-size: 1.7rem;
            line-height: 1.1;
            color: #1c2430;
          }
          .askpdf-brand p {
            margin: 2px 0 0 !important;
            padding: 0 !important;
            color: #5d6876;
            font-size: 0.96rem;
            line-height: 1.25;
          }

          /* White editorial cards (.panel) */
          [data-testid="stVerticalBlockBorderWrapper"] {
            background: #fffdf8 !important;
            border: 1px solid #d8d0c2 !important;
            border-radius: 18px !important;
            padding: 0.35rem 0.45rem !important;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.08) !important;
            overflow: hidden !important;
          }
          .askpdf-panel-title {
            margin: 0 !important;
            padding: 0 !important;
            font-family: "Iowan Old Style", Palatino, Georgia, serif;
            font-size: 1.22rem;
            line-height: 1.2;
            color: #1c2430;
            white-space: nowrap;
          }
          .askpdf-panel-count {
            text-align: right;
            color: #5d6876;
            font-size: 0.88rem;
            line-height: 1.2;
            white-space: nowrap;
          }
          .askpdf-legend {
            margin: 0.45rem 0 0.15rem;
            font-weight: 700;
            font-size: 0.92rem;
            color: #1c2430;
          }

          /* Hide overlapping Streamlit "Press Enter to submit form • 0/1000" text */
          [data-testid="InputInstructions"] {
            display: none !important;
          }

          /* Empty state: single unified dashed dropzone card */
          [class*="st-key-empty_dropzone"] > div > [data-testid="stVerticalBlockBorderWrapper"],
          .st-key-empty_dropzone {
            background: #fffdf8 !important;
            border: 2px dashed #c9bba6 !important;
            border-radius: 28px !important;
            padding: 36px 28px 30px !important;
            text-align: center !important;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.08) !important;
          }
          [class*="st-key-empty_dropzone"] h2,
          [class*="st-key-empty_dropzone"] p,
          [class*="st-key-empty_dropzone"] [data-testid="stMarkdownContainer"] {
            text-align: center !important;
          }
          .askpdf-drop-badge {
            width: 72px;
            height: 72px;
            margin: 0 auto 14px;
            border-radius: 20px;
            display: grid;
            place-items: center;
            background: #e7dfd0;
            color: #1f4e5f;
            font-weight: 700;
            letter-spacing: 0.06em;
          }
          .askpdf-drop-title {
            margin: 0 0 6px !important;
            font-family: "Iowan Old Style", Palatino, Georgia, serif;
            font-size: 1.65rem;
            color: #1c2430;
            text-align: center !important;
          }
          .askpdf-drop-sub {
            margin: 0 0 10px !important;
            color: #5d6876;
            font-size: 0.98rem;
            text-align: center !important;
          }
          .askpdf-drop-hint {
            margin: 12px 0 0 !important;
            color: #5d6876;
            font-size: 0.88rem;
            text-align: center !important;
          }
          .askpdf-feature-card {
            background: #fffdf8;
            border: 1px solid #d8d0c2;
            border-radius: 18px;
            padding: 20px;
            box-shadow: 0 18px 40px rgba(28, 36, 48, 0.08);
            height: 100%;
          }
          .askpdf-feature-card h3 {
            margin: 0 0 8px;
            font-family: "Iowan Old Style", Palatino, Georgia, serif;
            font-size: 1.08rem;
            color: #1c2430;
          }
          .askpdf-feature-card p {
            margin: 0;
            color: #5d6876;
            font-size: 0.93rem;
            line-height: 1.5;
          }

          /* Base buttons — exact Streamlit .st-key-* targeting */
          button[kind="primary"] {
            background: #1f4e5f !important;
            border: 1px solid #1f4e5f !important;
            color: #ffffff !important;
            border-radius: 12px !important;
            padding: 0.42rem 0.65rem !important;
            font-size: 0.9rem !important;
          }
          button[kind="secondary"] {
            background: #ffffff !important;
            border: 1px solid #d8d0c2 !important;
            color: #1c2430 !important;
            border-radius: 12px !important;
            padding: 0.42rem 0.55rem !important;
            font-size: 0.88rem !important;
          }
          button[kind="secondary"]:hover { background: #f4eee3 !important; }

          /* Unified Documents file cards (placed AFTER base button rules) */
          [class*="st-key-doc_list"] [data-testid="stVerticalBlock"],
          [class*="st-key-doc_list"] > div {
            gap: 0.35rem !important;
          }
          [class*="st-key-doc_row_"] {
            background: #ffffff !important;
            border: 1px solid #d8d0c2 !important;
            border-radius: 12px !important;
            padding: 0 !important;
            margin: 0 !important;
            height: auto !important;
            overflow: visible !important;
          }
          [class*="st-key-doc_row_"] [data-testid="stVerticalBlock"] {
            gap: 0 !important;
          }
          [class*="st-key-doc_row_active_"] {
            background: #f3ebe0 !important;
            border: 1.5px solid #c45c26 !important;
            color: #1c2430 !important;
          }
          [class*="st-key-doc_row_"] [data-testid="stHorizontalBlock"] {
            gap: 2px !important;
            padding: 2px 4px !important;
          }
          [class*="st-key-doc_row_"] button[kind="secondary"] {
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
            min-height: 32px !important;
            padding: 4px 6px !important;
            border-radius: 8px !important;
            color: #1c2430 !important;
          }
          [class*="st-key-doc_row_"] button[kind="secondary"] p {
            color: #1c2430 !important;
          }
          [class*="st-key-doc_row_"] button[kind="secondary"]:hover {
            background: rgba(28, 36, 48, 0.06) !important;
          }
          [class*="st-key-select_"] button,
          [class*="st-key-select_"] button > div,
          [class*="st-key-select_"] button [data-testid="stMarkdownContainer"] {
            width: 100% !important;
            display: flex !important;
            justify-content: flex-start !important;
            text-align: left !important;
          }
          [class*="st-key-select_"] button p {
            width: 100% !important;
            text-align: left !important;
            overflow: hidden !important;
            text-overflow: ellipsis !important;
            white-space: nowrap !important;
            font-size: 0.88rem !important;
            font-weight: 500 !important;
            margin: 0 !important;
          }
          [class*="st-key-doc_row_active_"] [class*="st-key-select_"] button p {
            font-weight: 700 !important;
          }
          [class*="st-key-del_"] button[kind="secondary"],
          [class*="st-key-del_"] button[kind="secondary"] p {
            color: #c43434 !important;
            padding: 4px 2px !important;
          }
          [class*="st-key-info_"] button[kind="secondary"] {
            padding: 4px 2px !important;
            font-weight: 600 !important;
          }
          [class*="st-key-chat_scope_"] button {
            min-height: 34px !important;
            padding: 0.3rem 0.5rem !important;
            font-size: 0.86rem !important;
          }
          [class*="st-key-generate_summary_btn"] button,
          [class*="st-key-open_chat_btn"] button,
          [data-testid="stFormSubmitButton"] button {
            background: #c45c26 !important;
            border: 1px solid #c45c26 !important;
            color: #ffffff !important;
            border-radius: 12px !important;
            min-height: 38px !important;
          }
          [class*="st-key-generate_summary_btn"] button p,
          [class*="st-key-open_chat_btn"] button p,
          [data-testid="stFormSubmitButton"] button p {
            color: #ffffff !important;
          }
          [class*="st-key-generate_summary_btn"] button:hover,
          [class*="st-key-open_chat_btn"] button:hover,
          [data-testid="stFormSubmitButton"] button:hover {
            background: #ab4e1f !important;
            border-color: #ab4e1f !important;
          }
          [data-testid="stForm"] {
            border: 0 !important;
            padding: 4px 0 0 !important;
            background: transparent !important;
          }
          [data-testid="stForm"] input {
            border-radius: 12px !important;
            border: 1px solid #d8d0c2 !important;
            background: #ffffff !important;
            color: #1c2430 !important;
            padding: 0.45rem 0.7rem !important;
          }

          /* File info card — contained neatly with crisp contrast */
          [class*="st-key-doc_row_"] [data-testid="stElementContainer"],
          [class*="st-key-doc_row_"] [data-testid="stMarkdown"],
          [class*="st-key-doc_row_"] [data-testid="stMarkdownContainer"] {
            margin: 0 !important;
            padding: 0 !important;
            height: auto !important;
          }
          .askpdf-doc-info {
            width: 100%;
            box-sizing: border-box;
            background: #e8e1d5;
            border-top: 1px solid #cfc4b2;
            border-radius: 0 0 11px 11px;
            padding: 8px 12px 11px;
            margin: 0;
            font-size: 0.81rem;
            line-height: 1.4;
            color: #1c2430;
          }
          .askpdf-doc-info.active {
            background: #e3d3bc;
            border-top: 1px solid #cfa98a;
            border-radius: 0 0 10.5px 10.5px;
            color: #1c2430;
          }
          .askpdf-doc-info div {
            display: flex;
            justify-content: space-between;
            gap: 8px;
            padding: 2px 0;
          }
          .askpdf-doc-info span { color: #4a5563; }
          .askpdf-doc-info.active span { color: #4a4035; }

          /* Summary & chat */
          .askpdf-meta {
            color: #5d6876;
            font-size: 0.88rem;
            margin: 0.1rem 0 0.65rem;
          }
          .askpdf-summary-text {
            line-height: 1.65;
            font-size: 0.98rem;
            color: #1c2430;
            margin-bottom: 1rem;
          }
          /* Chat bubbles: right = user, left = assistant with inline meta & citations */
          .askpdf-msg-row {
            display: flex;
            width: 100%;
            margin: 6px 0;
          }
          .askpdf-msg-row.user { justify-content: flex-end; }
          .askpdf-msg-row.assistant { justify-content: flex-start; }
          .askpdf-msg-user {
            background: #c45c26;
            color: #ffffff;
            border-radius: 16px 16px 4px 16px;
            padding: 9px 14px;
            max-width: 82%;
            line-height: 1.45;
            font-size: 0.94rem;
            box-shadow: 0 2px 6px rgba(196, 92, 38, 0.18);
            word-wrap: break-word;
          }
          .askpdf-msg-assistant {
            background: #f5f0e6;
            border: 1px solid #e1d8c8;
            color: #1c2430;
            border-radius: 16px 16px 16px 4px;
            padding: 10px 14px;
            max-width: 88%;
            line-height: 1.5;
            font-size: 0.94rem;
            word-wrap: break-word;
          }
          .askpdf-msg-meta {
            margin: 6px 0 0;
            color: #5d6876;
            font-size: 0.79rem;
          }
          .askpdf-cite-details {
            margin-top: 6px;
            font-size: 0.81rem;
          }
          .askpdf-cite-details summary {
            color: #c45c26;
            font-weight: 600;
            cursor: pointer;
            list-style: none;
            display: inline-block;
            user-select: none;
          }
          .askpdf-cite-details summary::-webkit-details-marker { display: none; }
          .askpdf-cite-details summary::before {
            content: "▸ ";
            font-size: 0.75rem;
          }
          .askpdf-cite-details[open] summary::before {
            content: "▾ ";
          }
          .askpdf-cite-list {
            margin-top: 6px;
            padding-top: 6px;
            border-top: 1px solid #e1d8c8;
          }
          .askpdf-cite {
            color: #5d6876;
            font-size: 0.8rem;
            margin: 0.2rem 0;
            line-height: 1.4;
          }
          .askpdf-conflict {
            margin-top: 6px;
            padding: 6px 9px;
            border-radius: 8px;
            background: #fef3dc;
            border: 1px solid #ecd29b;
            color: #6b4e16;
            font-size: 0.8rem;
          }
          [data-testid="stFileUploader"] section {
            background: #f7f3eb !important;
            border: 1px dashed #c9bba6 !important;
            border-radius: 14px !important;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state() -> None:
    with st.container(key="empty_dropzone"):
        st.markdown(
            """
            <div class="askpdf-drop-badge">PDF</div>
            <h2 class="askpdf-drop-title">Drop PDFs here</h2>
            <p class="askpdf-drop-sub">or click to choose files from your computer</p>
            """,
            unsafe_allow_html=True,
        )
        _, mid, _ = st.columns([1.2, 2.2, 1.2])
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
        st.markdown(
            '<p class="askpdf-drop-hint">PDF only · up to 20 files · 25 MB each · text-based files work best</p>',
            unsafe_allow_html=True,
        )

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
        render_pdf_canvas(active["bytes"], page_count=active["pageCount"], height=610)

        safe_pages = redact_pages(active["pages"])
        with st.expander("Extracted text for this page", expanded=False):
            if active["pageCount"] > 1:
                chosen = st.number_input(
                    "Show extracted text for page",
                    min_value=1,
                    max_value=active["pageCount"],
                    value=min(max(int(st.session_state.get("preview_page", 1)), 1), active["pageCount"]),
                    step=1,
                    key="extract_page_num",
                )
                st.session_state["preview_page"] = int(chosen)
            else:
                chosen = 1
            page_entry = next((p for p in safe_pages if p["page"] == int(chosen)), None)
            st.text((page_entry or {}).get("text") or "No selectable text found on this page.")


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


def _render_copy_button(text: str) -> None:
    payload = json.dumps(text)
    components.html(
        f"""<!DOCTYPE html><html><body style="margin:0;background:transparent;">
        <button id="copy" style="width:100%;height:34px;border:1px solid #d8d0c2;background:#fff;
        color:#1c2430;border-radius:12px;font-family:'Avenir Next','Segoe UI',sans-serif;
        font-size:13.5px;cursor:pointer;">Copy</button>
        <script>
          const btn = document.getElementById("copy");
          btn.addEventListener("click", async () => {{
            try {{
              await navigator.clipboard.writeText({payload});
              btn.textContent = "Copied!";
              setTimeout(() => (btn.textContent = "Copy"), 1500);
            }} catch (e) {{
              btn.textContent = "Blocked";
              setTimeout(() => (btn.textContent = "Copy"), 1500);
            }}
          }});
        </script></body></html>""",
        height=38,
        scrolling=False,
    )


def render_results_column(active: Dict) -> None:
    with st.container(border=True):
        if st.session_state.get("chat_open"):
            _render_chat_drawer(active)
            return

        _run_pending_summary()
        if st.button("Ask this PDF", key="open_chat_btn", type="primary"):
            st.session_state["chat_open"] = True
            st.rerun()

        result = redact_result(active.get("lastResult") or st.session_state.get("library_result"))
        export_doc = {"filename": active["filename"], "pageCount": active["pageCount"]}
        stem = "all-pdfs" if (result and result.get("scope") == "all") else active["filename"].rsplit(".", 1)[0]

        st.markdown('<h2 class="askpdf-panel-title" style="margin-top:0.2rem;">Summary</h2>', unsafe_allow_html=True)
        b_copy, b_txt, b_pdf = st.columns([0.9, 1.25, 1.25], gap="small", vertical_alignment="center")
        with b_copy:
            if result:
                _render_copy_button(result["summary"])
            else:
                st.button("Copy", key="copy_disabled", disabled=True, use_container_width=True)
        b_txt.download_button(
            "Download TXT",
            data=build_export_text(export_doc, result).encode("utf-8") if result else b"",
            file_name=f"{stem}-summary.txt",
            mime="text/plain",
            disabled=not result,
            use_container_width=True,
        )
        b_pdf.download_button(
            "Export as PDF",
            data=build_export_pdf(export_doc, result) if result else b"",
            file_name=f"{stem}-summary.pdf",
            mime="application/pdf",
            disabled=not result,
            use_container_width=True,
        )

        # Fixed scrollable body so Summary matches Preview height cleanly
        with st.container(height=535, border=False):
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
                f'<div class="askpdf-meta">{html.escape(result["length"])} summary of {html.escape(scope_label)}'
                f'{html.escape(mode_label)}{html.escape(words_label)}</div>',
                unsafe_allow_html=True,
            )
            escaped_summary = html.escape(result["summary"]).replace("\n", "<br>")
            st.markdown(f'<div class="askpdf-summary-text">{escaped_summary}</div>', unsafe_allow_html=True)

            takeaways = result.get("takeaways") or []
            if takeaways:
                st.markdown("#### Important takeaways")
                for item in takeaways:
                    st.markdown(f"- {item}")


def _render_chat_drawer(active: Dict) -> None:
    docs = documents()
    scope = st.session_state["chat_scope"]
    history = st.session_state["library_chat_history"] if scope == "all" else active["chatHistory"]

    h_title, h_clear, h_close = st.columns([2.2, 1, 1], gap="small", vertical_alignment="center")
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

    chat_box = st.container(height=465, border=False)
    with chat_box:
        redacted_history = redact_chat_history(history)
        if not redacted_history:
            empty_msg = "Ask a question across all uploaded PDFs." if scope == "all" else "Ask a question about the selected PDF."
            st.markdown(f'<p class="askpdf-meta">{empty_msg}</p>', unsafe_allow_html=True)
        for item in redacted_history:
            text_html = html.escape(str(item.get("text") or "")).replace("\n", "<br>")
            if not text_html:
                continue
            if item.get("role") == "user":
                st.markdown(
                    f'<div class="askpdf-msg-row user"><div class="askpdf-msg-user">{text_html}</div></div>',
                    unsafe_allow_html=True,
                )
                continue
            abstained = bool(item.get("abstained"))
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
                ""
                if abstained
                else (
                    ", ".join(files)
                    if is_multi and files
                    else (f"Pages {', '.join(str(p) for p in item['pages'])}" if item.get("pages") else "")
                )
            )
            conf_label = None if abstained else (item.get("confidence") or {}).get("label")
            conf_meta = f"Confidence: {conf_label}" if conf_label else ""
            meta = " · ".join(part for part in (loc_meta, conf_meta) if part)
            meta_html = f'<p class="askpdf-msg-meta">{html.escape(meta)}</p>' if meta else ""

            cite_html = ""
            if citations and not abstained:
                cite_items = []
                for cite in citations:
                    label = f"{cite['filename']} · p. {cite.get('page')}" if cite.get("filename") else f"p. {cite.get('page')}"
                    cite_items.append(
                        f'<p class="askpdf-cite"><strong>{html.escape(label)}:</strong> '
                        f'{html.escape(str(cite.get("quote") or ""))}</p>'
                    )
                cite_html = (
                    f'<details class="askpdf-cite-details">'
                    f'<summary>Show citations ({len(citations)})</summary>'
                    f'<div class="askpdf-cite-list">{"".join(cite_items)}</div>'
                    f'</details>'
                )

            conflict_html = "".join(
                f'<div class="askpdf-conflict"><strong>Conflict:</strong> {html.escape(str(c.get("detail") or ""))}</div>'
                for c in (item.get("contradictions") or [])
            )
            st.markdown(
                f'<div class="askpdf-msg-row assistant">'
                f'<div class="askpdf-msg-assistant">{text_html}{meta_html}{cite_html}{conflict_html}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        st.markdown('<div id="askpdf-chat-bottom"></div>', unsafe_allow_html=True)

    # Auto-scroll the chat container to the newest message whenever count/scope changes
    if redacted_history:
        scroll_token = f"{scope}-{len(redacted_history)}"
        components.html(
            f"""<script>
              (() => {{
                const token = "{scroll_token}";
                const parentDoc = window.parent?.document;
                if (!parentDoc) return;
                const scrollDown = () => {{
                  const marker = parentDoc.getElementById("askpdf-chat-bottom");
                  if (!marker) return;
                  let node = marker.parentElement;
                  while (node) {{
                    const style = window.parent.getComputedStyle(node);
                    const overflowY = style.overflowY;
                    if ((overflowY === "auto" || overflowY === "scroll") && node.scrollHeight > node.clientHeight) {{
                      node.scrollTop = node.scrollHeight;
                      break;
                    }}
                    node = node.parentElement;
                  }}
                }};
                scrollDown();
                setTimeout(scrollDown, 80);
                setTimeout(scrollDown, 220);
                void token;
              }})();
            </script>""",
            height=0,
            width=0,
        )

    placeholder = "Ask a question across all uploaded PDFs" if scope == "all" else "Ask a question about this PDF"
    with st.form("ask_form", clear_on_submit=True):
        f_in, f_btn = st.columns([3.8, 1.1], gap="small", vertical_alignment="center")
        question = f_in.text_input("Question", placeholder=placeholder, label_visibility="collapsed", max_chars=1000)
        submitted = f_btn.form_submit_button("Ask", type="primary", use_container_width=True)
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
