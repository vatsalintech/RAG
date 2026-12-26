"""AskPDF — Streamlit Community Cloud entrypoint matching the desktop Flask UI."""

from __future__ import annotations

import streamlit as st

from gemini_client import api_key as gemini_api_key
from streamlit_ui.sidebar import render_left_column
from streamlit_ui.state import active_document, init_state, load_runtime_config
from streamlit_ui.views import (
    inject_styles,
    render_empty_state,
    render_preview_column,
    render_results_column,
)


def main() -> None:
    st.set_page_config(
        page_title="AskPDF",
        page_icon="📄",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    load_runtime_config()
    init_state()
    inject_styles()

    st.markdown(
        """
        <header class="askpdf-brand">
          <div class="askpdf-mark">AP</div>
          <div>
            <h1>AskPDF</h1>
            <p>Upload, preview, summarize, and ask questions about up to 20 PDFs.</p>
          </div>
        </header>
        """,
        unsafe_allow_html=True,
    )

    if not gemini_api_key():
        st.warning(
            "Missing `GEMINI_API_KEY`. Add `GEMINI_API_KEY = \"your_key\"` in Streamlit "
            "**App Settings → Secrets** (or in a local `.env` file)."
        )

    active = active_document()
    if not active:
        render_empty_state()
        return

    left_col, viewer_col, results_col = st.columns([1.05, 1.85, 1.35], gap="medium")
    with left_col:
        render_left_column(active)
    with viewer_col:
        render_preview_column(active)
    with results_col:
        render_results_column(active)


if __name__ == "__main__":
    main()

