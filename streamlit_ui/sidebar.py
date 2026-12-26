"""Left-column Documents & Summarize panels mirroring the desktop Flask UI."""

from __future__ import annotations

import html
from typing import Dict, List

import streamlit as st

from streamlit_ui.state import (
    MAX_FILES,
    clear_all_documents,
    documents,
    ingest_uploads,
    remove_document,
)


SCOPE_LABELS = {
    "document": "This document",
    "page": "Current page",
    "pages": "Selected pages",
    "all": "All uploaded PDFs",
}


def render_left_column(active: Dict) -> None:
    docs = documents()

    # Documents panel
    with st.container(border=True):
        head_l, head_r = st.columns([2.4, 1], gap="small", vertical_alignment="center")
        head_l.markdown('<h2 class="askpdf-panel-title">Documents</h2>', unsafe_allow_html=True)
        head_r.markdown(
            f'<div class="askpdf-panel-count">{len(docs)} / {MAX_FILES}</div>',
            unsafe_allow_html=True,
        )

        open_info = st.session_state["open_doc_info"]
        with st.container(key="doc_list"):
            for doc in docs:
                is_active = doc["id"] == active["id"]
                info_open = doc["id"] in open_info
                row_key = f"doc_row_active_{doc['id']}" if is_active else f"doc_row_{doc['id']}"
                with st.container(key=row_key):
                    c_name, c_info, c_del = st.columns([4.4, 0.85, 0.85], gap="small", vertical_alignment="center")
                    if c_name.button(
                        doc["filename"],
                        key=f"select_{doc['id']}",
                        help=doc["filename"],
                        use_container_width=True,
                    ):
                        if not is_active:
                            st.session_state["active_doc_id"] = doc["id"]
                            st.session_state["preview_page"] = 1
                            st.session_state["selected_pages"] = [1]
                            st.rerun()
                    if c_info.button(
                        "i",
                        key=f"info_{doc['id']}",
                        help=f"Show details for {doc['filename']}",
                        use_container_width=True,
                    ):
                        if info_open:
                            open_info.discard(doc["id"])
                        else:
                            open_info.add(doc["id"])
                        st.rerun()
                    if c_del.button(
                        "✕",
                        key=f"del_{doc['id']}",
                        help=f"Remove {doc['filename']}",
                        use_container_width=True,
                    ):
                        remove_document(doc["id"])
                        st.rerun()

                    if info_open:
                        page_label = "1 page" if doc["pageCount"] == 1 else f"{doc['pageCount']} pages"
                        info_cls = "askpdf-doc-info active" if is_active else "askpdf-doc-info"
                        st.markdown(
                            f'<div class="{info_cls}">'
                            f'<div><span>Pages</span><strong>{html.escape(page_label)}</strong></div>'
                            f'<div><span>Extracted words</span><strong>{doc["totalWords"]}</strong></div>'
                            f'<div><span>File size</span><strong>{html.escape(doc["sizeLabel"])}</strong></div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

        st.markdown('<div style="height:6px"></div>', unsafe_allow_html=True)
        act_l, act_r = st.columns(2, gap="small", vertical_alignment="center")
        if act_r.button("Remove all", key="remove_all_btn", use_container_width=True):
            clear_all_documents()
            st.rerun()
        with act_l.popover("Add PDFs", use_container_width=True, disabled=len(docs) >= MAX_FILES):
            more_files = st.file_uploader(
                "Upload additional PDFs",
                type=["pdf"],
                accept_multiple_files=True,
                key=f"add_uploader_{st.session_state['uploader_key']}",
            )
            if more_files:
                before = len(st.session_state["doc_order"])
                ingest_uploads(more_files)
                if len(st.session_state["doc_order"]) > before:
                    st.session_state["uploader_key"] += 1
                    st.rerun()

    # Summarize panel
    with st.container(border=True):
        st.markdown('<h2 class="askpdf-panel-title">Summarize</h2>', unsafe_allow_html=True)
        st.markdown('<p class="askpdf-legend">Scope</p>', unsafe_allow_html=True)
        scope = st.radio(
            "Scope",
            options=list(SCOPE_LABELS.keys()),
            index=list(SCOPE_LABELS.keys()).index(st.session_state["summary_scope"]),
            format_func=lambda key: SCOPE_LABELS[key],
            label_visibility="collapsed",
        )
        st.session_state["summary_scope"] = scope

        selected_pages: List[int] = list(range(1, active["pageCount"] + 1))
        if scope == "page":
            chosen = st.number_input(
                "Page number",
                min_value=1,
                max_value=active["pageCount"],
                value=min(max(int(st.session_state.get("preview_page", 1)), 1), active["pageCount"]),
                step=1,
            )
            selected_pages = [int(chosen)]
            st.session_state["preview_page"] = int(chosen)
        elif scope == "pages":
            valid_defaults = [p for p in st.session_state["selected_pages"] if 1 <= p <= active["pageCount"]]
            if not valid_defaults:
                valid_defaults = [1]
            selected_pages = st.multiselect(
                "Pages",
                options=list(range(1, active["pageCount"] + 1)),
                default=valid_defaults,
                label_visibility="collapsed",
                placeholder="Choose pages…",
            )
            st.session_state["selected_pages"] = sorted(selected_pages)
        elif scope == "all":
            selected_pages = []

        st.markdown('<p class="askpdf-legend">Length</p>', unsafe_allow_html=True)
        l_cols = st.columns(3, gap="small")
        for col, key, label in zip(
            l_cols,
            ("short", "medium", "detailed"),
            ("Short", "Medium", "Detailed"),
        ):
            is_selected = st.session_state["summary_length"] == key
            if col.button(
                label,
                key=f"len_{key}",
                type="primary" if is_selected else "secondary",
                use_container_width=True,
            ):
                st.session_state["summary_length"] = key
                st.rerun()

        st.markdown('<div style="height:6px"></div>', unsafe_allow_html=True)
        if st.button("Generate summary", key="generate_summary_btn", type="primary", use_container_width=True):
            if scope == "pages" and not selected_pages:
                st.error("Select at least one page to summarize.")
            else:
                st.session_state["chat_open"] = False
                st.session_state["pending_summary"] = {
                    "doc_id": active["id"],
                    "scope": scope,
                    "length": st.session_state["summary_length"],
                    "pages": selected_pages,
                }
                st.rerun()
