"""Session-state housekeeping: one place that wipes everything about user files."""
from __future__ import annotations

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

# Everything not listed here is treated as user data and removed by clear_files().
_KEEP = {"user", "last_seen", "nonce", "tool", "sid", "track", "dashboard"}


def clear_files() -> None:
    """Drop every uploaded file, result, thumbnail and form value of this session."""
    ctx = get_script_run_ctx()
    if ctx is not None:
        # Streamlit otherwise holds uploaded bytes in RAM until the session ends.
        ctx.uploaded_file_mgr.remove_session_files(ctx.session_id)
    for key in list(st.session_state.keys()):
        if key not in _KEEP:
            del st.session_state[key]
    st.session_state["nonce"] = st.session_state.get("nonce", 0) + 1


def clear_work(*_: object) -> None:
    """Drop results and thumbnails derived from the previous upload."""
    for key in list(st.session_state.keys()):
        if str(key).startswith("work_"):
            del st.session_state[key]


def k(name: str) -> str:
    """Widget key that changes after clear_files(), so the widget comes back empty."""
    return f"{name}_{st.session_state.get('nonce', 0)}"
