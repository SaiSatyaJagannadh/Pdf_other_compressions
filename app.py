"""PDF Toolkit: optional login gate, home grid and routing."""
from __future__ import annotations

import threading
from importlib import import_module

import streamlit as st

st.set_page_config(page_title="PDF Toolkit", page_icon=":material/picture_as_pdf:", layout="wide",
                   initial_sidebar_state="collapsed")

import auth
import ui
from tools import BY_SLUG
from utils.errors import UserError
from utils.system import missing


@st.cache_resource
def _engine_lock() -> threading.RLock:
    """MuPDF is not thread-safe, and memory is tight."""
    # ponytail: one job at a time for the whole app. Move jobs to worker processes if visitors queue up.
    return threading.RLock()


def open_tool(slug: str) -> None:
    """Render one tool. Errors become messages, never a crash."""
    tool = BY_SLUG[slug]
    ui.heading(tool.name, tool.description)
    if lacking := missing(tool.needs):
        st.error(f"This tool is unavailable. Not installed on this server: {', '.join(lacking)}.")
        return
    try:
        with _engine_lock():
            import_module(tool.path).render()
    except UserError as exc:
        st.error(str(exc))
    except Exception as exc:
        ui.report(exc)


ui.inject_css()
auth.require_login()
auth.watch_idle()
if "tool" not in st.session_state:  # a shared link such as ?tool=merge
    st.session_state["tool"] = st.query_params.get("tool")
ui.topbar()
if st.session_state["tool"] in BY_SLUG:
    open_tool(st.session_state["tool"])
else:
    ui.home()
ui.footer()
