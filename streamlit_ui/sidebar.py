"""Sidebar controls for the AskPDF Streamlit UI."""

from __future__ import annotations

from typing import Dict, List, Optional

import streamlit as st

from gemini_client import api_key as gemini_api_key
from streamlit_ui.state import (
    MAX_FILES,
    clear_all_documents,
    documents,
    ingest_uploads,
    remove_document,
)


def render_sidebar(active_doc: Optional[Dict]) -> None:
    with st.sidebar:
        st.markdown(
            """
            <div class="askpdf-brand">
              <div class="askpdf-mark">AP</div>
              <div>
                <h1 style="font-size:1.3rem;">AskPDF</h1>
                <p style="font-size:0.82rem;">Summarize &amp; ask your PDFs</p>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if not gemini_api_key():
            st.warning(
                "Missing `GEMINI_API_KEY`. Add it in Streamlit **App Settings → Secrets** "
                "(or in a local `.env` file) to enable summaries and Q&A."
            )

        uploaded = st.file_uploader(
            f"Upload PDFs (up to {MAX_FILES}, 25 MB each)",
            type=["pdf"],
            accept_multiple_files=True,
            key=f"pdf_uploader_{st.session_state['uploader_key']}",
        )
        ingest_uploads(uploaded)

        docs = documents()
        if not docs:
            st.caption("Tip: `samples/sample.pdf` is included in the repo for quick testing.")
            return

        st.divider()
        header_col, clear_col = st.columns([3, 2])
        header_col.markdown(f"**Documents** ({len(docs)}/{MAX_FILES})")
        if clear_col.button("Clear all", use_container_width=True):
            clear_all_documents()
            st.rerun()

        labels = {doc["id"]: doc["filename"] for doc in docs}
        current_id = active_doc["id"] if active_doc else docs[0]["id"]
        selected_id = st.radio(
            "Select active PDF",
            options=[doc["id"] for doc in docs],
            index=[doc["id"] for doc in docs].index(current_id),
            format_func=lambda doc_id: labels[doc_id],
            label_visibility="collapsed",
        )
        if selected_id != st.session_state.get("active_doc_id"):
            st.session_state["active_doc_id"] = selected_id
            st.session_state["preview_page"] = 1
            st.rerun()

        active = st.session_state["docs"][selected_id]
        status_label = {
            "ready": "Ready for Q&A",
            "error": "Q&A error",
            "pending": "Indexes on first question",
        }.get(active.get("ragStatus") or "pending", "Pending")
        with st.expander("Document info", expanded=False):
            st.write(f"**Pages:** {active['pageCount']}")
            st.write(f"**Extracted words:** {active['totalWords']}")
            st.write(f"**File size:** {active['sizeLabel']}")
            st.write(f"**Q&A status:** {status_label}")
            if st.button("Remove this PDF", key=f"remove_{active['id']}", use_container_width=True):
                remove_document(active["id"])
                st.rerun()

        st.divider()
        st.markdown("**Summary settings**")
        length = st.radio(
            "Length",
            options=["short", "medium", "detailed"],
            index=1,
            horizontal=True,
            format_func=str.title,
        )
        scope_map = {
            "document": "This PDF",
            "page": "One page",
            "pages": "Selected pages",
            "all": "All PDFs",
        }
        scope = st.selectbox(
            "Scope",
            options=list(scope_map.keys()),
            format_func=lambda key: scope_map[key],
        )
        selected_pages: List[int] = list(range(1, active["pageCount"] + 1))
        if scope == "page":
            chosen = st.number_input(
                "Page number",
                min_value=1,
                max_value=active["pageCount"],
                value=min(st.session_state.get("preview_page", 1), active["pageCount"]),
                step=1,
            )
            selected_pages = [int(chosen)]
        elif scope == "pages":
            selected_pages = st.multiselect(
                "Pages to summarize",
                options=list(range(1, active["pageCount"] + 1)),
                default=[1],
            )
        elif scope == "all":
            selected_pages = []

        if st.button("Summarize", type="primary", use_container_width=True):
            if scope == "pages" and not selected_pages:
                st.error("Select at least one page to summarize.")
            else:
                st.session_state["view"] = "Summary"
                st.session_state["pending_summary"] = {
                    "doc_id": active["id"],
                    "scope": scope,
                    "length": length,
                    "pages": selected_pages,
                }
                st.rerun()
