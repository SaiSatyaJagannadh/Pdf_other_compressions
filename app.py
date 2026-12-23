"""PDF Toolkit: login gate, home grid and routing."""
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
    # ponytail: one job at a time for the whole app. Fine for one user.
    return threading.RLock()


def open_tool(slug: str) -> None:
    """Render one tool. Errors become messages, never a crash."""
    tool = BY_SLUG[slug]
    st.button("All tools", key="back", icon=":material/arrow_back:", type="tertiary",
              on_click=ui.go, args=(None,))
    st.title(tool.name, anchor=False)
    st.markdown(tool.description)
    if lacking := missing(tool.needs):
        st.error(f"This tool is unavailable. Not installed on this server: {', '.join(lacking)}.")
        return
    try:
        with _engine_lock():
            import_module(f"tools.{slug}").render()
    except UserError as exc:
        st.error(str(exc))
        return
    except Exception as exc:
        ui.report(exc)
        return
    ui.show_result()


ui.inject_css()
auth.require_login()
auth.watch_idle()
ui.topbar()
if st.session_state.get("tool") in BY_SLUG:
    open_tool(st.session_state["tool"])
else:
    ui.home()
