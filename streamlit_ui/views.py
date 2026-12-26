"""Main workspace views (styles, summary, preview, and chat) for Streamlit."""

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
    assistant_history_entry,
    documents,
    ensure_doc_index,
    session_query_cache,
)
from summarizer import SummarizerError, summarize_library, summarize_pages


def inject_styles() -> None:
    st.markdown(
        """
        <style>
          .askpdf-brand {
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 0.5rem;
          }
          .askpdf-mark {
            width: 44px;
            height: 44px;
            border-radius: 14px;
            display: grid;
            place-items: center;
            background: #1f4e5f;
            color: #ffffff;
            font-weight: 700;
            font-size: 1rem;
            letter-spacing: 0.04em;
            flex-shrink: 0;
          }
          .askpdf-brand h1 {
            margin: 0;
            font-size: 1.65rem;
            line-height: 1.15;
            color: #1c2430;
          }
          .askpdf-brand p {
            margin: 2px 0 0;
            color: #5d6876;
            font-size: 0.94rem;
          }
          .askpdf-meta {
            color: #5d6876;
            font-size: 0.88rem;
            margin-bottom: 0.5rem;
          }
          .askpdf-card {
            background: #fffdf8;
            border: 1px solid #d8d0c2;
            border-radius: 16px;
            padding: 1.15rem 1.3rem;
            margin-bottom: 0.85rem;
          }
          .askpdf-cite {
            color: #5d6876;
            font-size: 0.86rem;
            margin: 0.25rem 0;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )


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
        fraction = min(max(current / total, 0.0), 1.0)
        progress_bar.progress(fraction, text=str(update.get("message") or "Summarizing…"))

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
        progress_bar.progress(1.0, text="Summary ready.")
        progress_bar.empty()
    except (SummarizerError, PdfError, SecurityError) as exc:
        progress_bar.empty()
        st.error(exc.message)
    except Exception:
        progress_bar.empty()
        st.error("Summary generation failed. Please try again.")


def render_summary_view(active: Dict) -> None:
    _run_pending_summary()
    result = active.get("lastResult") or st.session_state.get("library_result")
    result = redact_result(result)
    if not result:
        st.info("Choose a summary length and scope in the sidebar, then click **Summarize**.")
        return

    scope_val = result.get("scope", "document")
    if scope_val == "all":
        scope_label = f"all uploaded PDFs ({result.get('documentCount') or len(documents())})"
    elif scope_val == "document":
        scope_label = active["filename"]
    elif scope_val == "page":
        scope_label = f"{active['filename']} · page {result['pages'][0]}"
    else:
        pages_str = ", ".join(str(p) for p in result.get("pages") or [])
        scope_label = f"{active['filename']} · pages {pages_str}"

    mode_label = f" · chunked ({result.get('chunkCount')} parts)" if result.get("mode") == "chunked" else ""
    words_label = f" · {result['generatedWordCount']} words" if result.get("generatedWordCount") else ""
    st.markdown(
        f'<div class="askpdf-meta">{html.escape(result["length"].title())} summary of {html.escape(scope_label)} '
        f"· Gemini{html.escape(mode_label)}{html.escape(words_label)}</div>",
        unsafe_allow_html=True,
    )
    escaped_summary = html.escape(result["summary"]).replace("\n", "<br>")
    st.markdown(f'<div class="askpdf-card">{escaped_summary}</div>', unsafe_allow_html=True)

    takeaways = result.get("takeaways") or []
    if takeaways:
        st.subheader("Important takeaways")
        for item in takeaways:
            st.markdown(f"- {item}")

    export_doc = {"filename": active["filename"], "pageCount": active["pageCount"]}
    stem = "all-pdfs" if scope_val == "all" else active["filename"].rsplit(".", 1)[0]
    col1, col2, _ = st.columns([1, 1, 3])
    col1.download_button(
        "Download TXT",
        data=build_export_text(export_doc, result).encode("utf-8"),
        file_name=f"{stem}-summary.txt",
        mime="text/plain",
        use_container_width=True,
    )
    col2.download_button(
        "Export PDF",
        data=build_export_pdf(export_doc, result),
        file_name=f"{stem}-summary.pdf",
        mime="application/pdf",
        use_container_width=True,
    )


def render_preview_view(active: Dict) -> None:
    page_count = active["pageCount"]
    col_prev, col_input, col_next, _ = st.columns([1, 1.5, 1, 4])
    current_page = min(max(int(st.session_state.get("preview_page", 1)), 1), page_count)
    if col_prev.button("← Prev", disabled=current_page <= 1, use_container_width=True):
        st.session_state["preview_page"] = current_page - 1
        st.rerun()
    chosen = col_input.number_input(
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
    if col_next.button("Next →", disabled=current_page >= page_count, use_container_width=True):
        st.session_state["preview_page"] = current_page + 1
        st.rerun()

    st.caption(f"Page {current_page} of {page_count} · {active['filename']} ({active['sizeLabel']})")

    if hasattr(st, "pdf"):
        try:
            st.pdf(active["bytes"])
        except Exception:
            pass
    elif len(active["bytes"]) <= 4 * 1024 * 1024:
        b64 = base64.b64encode(active["bytes"]).decode("ascii")
        st.markdown(
            f'<iframe src="data:application/pdf;base64,{b64}#page={current_page}" '
            'width="100%" height="580" style="border:1px solid #d8d0c2;border-radius:12px;"></iframe>',
            unsafe_allow_html=True,
        )

    safe_pages = redact_pages(active["pages"])
    page_entry = next((p for p in safe_pages if p["page"] == current_page), None)
    with st.expander(f"Extracted text — page {current_page}", expanded=True):
        st.text((page_entry or {}).get("text") or "No selectable text found on this page.")


def render_chat_view(active: Dict) -> None:
    docs = documents()
    top_left, top_right = st.columns([3, 1])
    scope_choice = top_left.radio(
        "Question scope",
        options=["document", "all"],
        index=0 if st.session_state["chat_scope"] != "all" else 1,
        horizontal=True,
        format_func=lambda key: "This PDF" if key == "document" else f"All PDFs ({len(docs)})",
        label_visibility="collapsed",
    )
    st.session_state["chat_scope"] = scope_choice

    history = (
        st.session_state["library_chat_history"]
        if scope_choice == "all"
        else active["chatHistory"]
    )
    if top_right.button("Clear chat", disabled=not history, use_container_width=True):
        if scope_choice == "all":
            st.session_state["library_chat_history"] = []
        else:
            active["chatHistory"] = []
        st.rerun()

    if scope_choice == "all":
        ready_count = sum(1 for doc in docs if doc.get("ragStatus") == "ready" and doc.get("index"))
        st.caption(
            f"Searching all {len(docs)} uploaded PDFs ({ready_count} indexed so far; unindexed PDFs prepare automatically when you ask)."
        )
    else:
        status = active.get("ragStatus") or "pending"
        st.caption(
            f"Ready to answer questions about **{active['filename']}**."
            if status == "ready"
            else f"**{active['filename']}** will be indexed automatically when you ask your first question."
        )

    redacted_history = redact_chat_history(history)
    if not redacted_history:
        st.info(
            "Ask a question across all uploaded PDFs."
            if scope_choice == "all"
            else f"Ask a question about **{active['filename']}**."
        )
    for item in redacted_history:
        role = "user" if item.get("role") == "user" else "assistant"
        with st.chat_message(role):
            st.write(item.get("text") or "")
            if role == "assistant":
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
                    st.caption(meta)
                if citations:
                    with st.expander(f"Show citations ({len(citations)})", expanded=False):
                        for cite in citations:
                            label = (
                                f"{cite['filename']} · p. {cite.get('page')}"
                                if cite.get("filename")
                                else f"p. {cite.get('page')}"
                            )
                            st.markdown(
                                f'<p class="askpdf-cite"><strong>{html.escape(label)}:</strong> '
                                f'{html.escape(str(cite.get("quote") or ""))}</p>',
                                unsafe_allow_html=True,
                            )
                for conflict in item.get("contradictions") or []:
                    st.warning(f"Conflict: {conflict.get('detail') or ''}")

    placeholder = (
        "Ask a question across all uploaded PDFs"
        if scope_choice == "all"
        else f"Ask a question about {active['filename']}"
    )
    question = st.chat_input(placeholder)
    if not question or not question.strip():
        return
    _handle_question(active, question.strip(), scope_choice)


def _handle_question(active: Dict, cleaned: str, scope_choice: str) -> None:
    docs = documents()
    try:
        if scope_choice == "all":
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
