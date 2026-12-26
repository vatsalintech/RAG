"""Desktop-exact CSS theme, empty state, preview, summary, and chat drawer."""

from __future__ import annotations

import html
import json
from pathlib import Path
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


_STYLES_PATH = Path(__file__).with_name("styles.css")


@st.cache_data(show_spinner=False)
def _load_styles() -> str:
    return _STYLES_PATH.read_text(encoding="utf-8")


def inject_styles() -> None:
    st.markdown(f"<style>{_load_styles()}</style>", unsafe_allow_html=True)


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
        st.session_state.pop("pending_question", None)
        if scope == "all":
            st.session_state["library_chat_history"] = []
        else:
            active["chatHistory"] = []
        st.rerun()
    if h_close.button("Close", key="close_chat_btn", use_container_width=True):
        st.session_state.pop("pending_question", None)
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

    pending = st.session_state.get("pending_question")
    is_pending_here = bool(
        pending
        and pending.get("scope") == scope
        and (scope == "all" or pending.get("doc_id") == active["id"])
    )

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
        if is_pending_here:
            st.markdown(
                '<div class="askpdf-msg-row assistant">'
                '<div class="askpdf-msg-assistant askpdf-thinking">Thinking…</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        st.markdown('<div id="askpdf-chat-bottom"></div>', unsafe_allow_html=True)

    placeholder = "Ask a question across all uploaded PDFs" if scope == "all" else "Ask a question about this PDF"
    with st.form("ask_form", clear_on_submit=True):
        f_in, f_btn = st.columns([3.8, 1.1], gap="small", vertical_alignment="center")
        question = f_in.text_input("Question", placeholder=placeholder, label_visibility="collapsed", max_chars=1000)
        submitted = f_btn.form_submit_button("Ask", type="primary", use_container_width=True)

    # Auto-scroll chat to newest message and keep cursor focused inside the question input
    ui_token = f"{scope}-{len(redacted_history)}-{1 if is_pending_here else 0}"
    components.html(
        f"""<script>
          (() => {{
            const token = "{ui_token}";
            const parentDoc = window.parent?.document;
            if (!parentDoc) return;
            const scrollDown = () => {{
              const marker = parentDoc.getElementById("askpdf-chat-bottom");
              if (!marker) return;
              let node = marker.parentElement;
              while (node) {{
                const overflowY = window.parent.getComputedStyle(node).overflowY;
                if ((overflowY === "auto" || overflowY === "scroll") && node.scrollHeight > node.clientHeight) {{
                  node.scrollTop = node.scrollHeight;
                  break;
                }}
                node = node.parentElement;
              }}
            }};
            const focusInput = () => {{
              const input = parentDoc.querySelector('[data-testid="stForm"] input');
              if (input && parentDoc.activeElement !== input) {{
                input.focus();
              }}
            }};
            scrollDown();
            focusInput();
            setTimeout(() => {{ scrollDown(); focusInput(); }}, 80);
            setTimeout(() => {{ scrollDown(); focusInput(); }}, 220);
            void token;
          }})();
        </script>""",
        height=0,
        width=0,
    )

    if submitted and question and question.strip():
        cleaned = question.strip()
        target_history = (
            st.session_state["library_chat_history"]
            if scope == "all"
            else active["chatHistory"]
        )
        updated = list(target_history)
        updated.append({"role": "user", "text": cleaned, "scope": scope})
        if scope == "all":
            st.session_state["library_chat_history"] = updated[-20:]
        else:
            active["chatHistory"] = updated[-20:]
        st.session_state["pending_question"] = {
            "scope": scope,
            "doc_id": active["id"],
            "text": cleaned,
        }
        st.rerun()

    if is_pending_here:
        pending_job = st.session_state.pop("pending_question", None)
        if pending_job:
            _handle_question(active, pending_job["text"], pending_job["scope"])


def _handle_question(active: Dict, cleaned: str, scope: str) -> None:
    docs = documents()
    target_history = (
        st.session_state["library_chat_history"]
        if scope == "all"
        else active["chatHistory"]
    )
    prior_history = list(target_history[:-1]) if target_history and target_history[-1].get("role") == "user" else list(target_history)
    try:
        if scope == "all":
            unindexed = [doc for doc in docs if not (doc.get("ragStatus") == "ready" and doc.get("index"))]
            if unindexed:
                for doc in unindexed:
                    ensure_doc_index(doc)
            ready_docs = [doc for doc in docs if doc.get("ragStatus") == "ready" and doc.get("index")]
            if not ready_docs:
                raise RagError("None of the uploaded PDFs could be indexed for questions.", 503)
            combined_index = combine_indices(ready_docs)
            combined_text = "\n".join(pages_text(doc.get("pages") or []) for doc in ready_docs)
            cache = session_query_cache(st.session_state.get("library_query_cache"), combined_index)
            result = ask_document(
                combined_index,
                cleaned,
                cache=cache,
                history=prior_history,
                document_text=combined_text,
                scope="all",
            )
            st.session_state["library_query_cache"] = cache
            updated = list(st.session_state["library_chat_history"])
            updated.append(assistant_history_entry(result))
            st.session_state["library_chat_history"] = updated[-20:]
        else:
            if not (active.get("ragStatus") == "ready" and active.get("index")):
                if not ensure_doc_index(active):
                    raise RagError(active.get("ragError") or "This PDF is not ready for questions.", 503)
            cache = session_query_cache(active.get("queryCache"), active["index"])
            result = ask_document(
                active["index"],
                cleaned,
                cache=cache,
                history=prior_history,
                document_text=pages_text(active.get("pages") or []),
                scope="document",
            )
            active["queryCache"] = cache
            updated = list(active["chatHistory"])
            updated.append(assistant_history_entry(result))
            active["chatHistory"] = updated[-20:]
        st.rerun()
    except (RagError, SecurityError) as exc:
        st.error(exc.message)
    except Exception:
        st.error("Could not answer this question right now. Please try again.")
