"""AskPDF — Streamlit Community Cloud entrypoint.

Reuses the shared backend modules while keeping all uploaded documents,
indexes, query caches, and chat histories isolated in ``st.session_state``.
"""

from __future__ import annotations

import streamlit as st

from streamlit_ui.sidebar import render_sidebar
from streamlit_ui.state import active_document, init_state, load_runtime_config
from streamlit_ui.views import (
    inject_styles,
    render_chat_view,
    render_preview_view,
    render_summary_view,
)


def main() -> None:
    st.set_page_config(page_title="AskPDF", page_icon="📄", layout="wide")
    load_runtime_config()
    init_state()
    inject_styles()

    render_sidebar(active_document())
    active = active_document()

    st.markdown(
        """
        <div class="askpdf-brand">
          <div class="askpdf-mark">AP</div>
          <div>
            <h1>AskPDF</h1>
            <p>Upload, preview, summarize, and ask grounded questions across up to 20 PDFs.</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not active:
        st.markdown(
            '<div class="askpdf-card">'
            "<strong>Get started:</strong> upload one or more text-based PDFs in the sidebar "
            "to generate short, medium, or detailed summaries and ask grounded questions with citations."
            "</div>",
            unsafe_allow_html=True,
        )
        col1, col2, col3 = st.columns(3)
        col1.markdown("**Multi-PDF workspace**\n\nUpload up to 20 PDFs, preview pages, and switch files anytime.")
        col2.markdown("**Abstractive summaries**\n\nShort, medium, or detailed summaries of one page, selected pages, a file, or all PDFs.")
        col3.markdown("**Grounded RAG Q&A**\n\nToggle **This PDF** or **All PDFs**, with citations, confidence checks, and safety filtering.")
        return

    view = st.radio(
        "Workspace view",
        options=["Summary", "Ask PDFs", "Preview"],
        index=["Summary", "Ask PDFs", "Preview"].index(st.session_state["view"]),
        horizontal=True,
        label_visibility="collapsed",
    )
    st.session_state["view"] = view
    st.divider()

    if view == "Summary":
        render_summary_view(active)
    elif view == "Ask PDFs":
        render_chat_view(active)
    else:
        render_preview_view(active)


if __name__ == "__main__":
    main()
