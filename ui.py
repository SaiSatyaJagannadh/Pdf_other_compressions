"""Look and feel, plus the upload -> process -> download helpers every tool uses."""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

import streamlit as st

import auth
from tools import CATEGORIES, TOOLS, Tool
from utils import pdf
from utils.errors import UserError
from utils.files import human_size, looks_like
from utils.state import clear_files, clear_work, k
from utils.system import missing

MAX_MB = 200
PRIVACY_NOTE = "Files are processed and deleted immediately. Nothing is stored."
GENERIC_ERROR = (
    "This file could not be processed. It may be damaged or use an unsupported feature. "
    "Try Repair PDF first."
)
log = logging.getLogger("pdf_toolkit")


@dataclass
class Upload:
    """One validated upload, held in memory only."""

    id: str
    name: str
    data: bytes


@dataclass
class Result:
    """Output of a tool, ready to download."""

    data: bytes
    name: str
    mime: str = "application/pdf"
    message: str = "Your file is ready."
    warning: str = ""
    preview: bytes | None = None


# ---------------------------------------------------------------- styling

@st.cache_data
def _css() -> str:
    """Stylesheet. Static, so safe to cache."""
    accents = "\n".join(
        f'[class*="st-key-card_{t.slug}"] {{ --accent: {CATEGORIES[t.category][0]}; '
        f"--tint: {CATEGORIES[t.category][1]}; }}"
        for t in TOOLS
    )
    return f"<style>{_BASE_CSS}{accents}</style>"


_BASE_CSS = """
.block-container { max-width: 1120px; padding-top: 1.5rem; padding-bottom: 3rem; }
[data-testid="stHeader"] { background: transparent; }

.st-key-topbar { border-bottom: 1px solid #D9DAE3; padding-bottom: .75rem; }
.st-key-topbar .stButton button p { white-space: nowrap; }
.st-key-go_home button { font-size: 1.15rem; font-weight: 700; padding-left: 0; }
.st-key-go_home button p { font-size: 1.15rem; font-weight: 700; }

.block-container h1 { font-size: 2.1rem; padding-top: .5rem; }
.block-container h3 { font-size: 1.25rem; padding-bottom: .3rem; }

/* Home grid */
[class*="st-key-grid_"] {
  display: grid !important; gap: .9rem;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
}
[class*="st-key-card_"] {
  position: relative; background: var(--tint); border: 1px solid transparent;
  border-radius: .9rem; padding: 1.1rem; height: 100%;
  transition: border-color .15s, box-shadow .15s;
}
[class*="st-key-card_"]:not([class*="st-key-card_off_"]):hover {
  border-color: var(--accent); box-shadow: 0 6px 18px rgba(34,35,46,.10);
}
[class*="st-key-card_"]:has(button:focus-visible) { outline: 3px solid var(--accent); outline-offset: 2px; }
.tool-icon {
  display: inline-flex; align-items: center; justify-content: center;
  width: 2.75rem; height: 2.75rem; border-radius: .7rem; background: var(--accent); color: #fff;
  font-family: "Material Symbols Rounded"; font-size: 1.6rem; line-height: 1;
  font-feature-settings: "liga"; -webkit-font-smoothing: antialiased; user-select: none;
}
.tool-name { font-weight: 700; font-size: 1.05rem; margin: .7rem 0 .15rem; color: #22232E; }
.tool-desc { font-size: .88rem; line-height: 1.4; color: #4B4D5E; margin: 0; }
.tool-off { font-size: .82rem; color: #8A3B00; margin: .4rem 0 0; }
[class*="st-key-card_off_"] { background: #ECECF1; }
[class*="st-key-card_off_"] .tool-icon { background: #6E7080; }
/* The real button covers the whole card: one big target, still reachable by keyboard. */
[class*="st-key-open_"] { position: absolute !important; inset: 0; width: 100% !important; height: 100% !important; }
[class*="st-key-open_"] * { width: 100% !important; height: 100% !important; }
[class*="st-key-open_"] button, [class*="st-key-open_"] button * {
  background: transparent !important; border-color: transparent !important;
  color: transparent !important; box-shadow: none !important; outline: none;
}

/* Upload area */
[data-testid="stFileUploaderDropzone"] {
  min-height: 210px; border: 2px dashed #B4B6C6; border-radius: 1rem; background: #fff;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: .8rem; text-align: center;
}
[data-testid="stFileUploaderDropzone"] > * {
  flex: 0 0 auto !important; height: auto !important; justify-content: center; text-align: center;
}
[data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"] {
  background: #D92D20; border-color: #D92D20; color: #fff; min-height: 3rem; padding: 0 1.6rem; font-weight: 700;
}
[data-testid="stFileUploaderDropzone"]:hover { border-color: #D92D20; background: #FFF8F7; }

/* Buttons and result */
.stButton button[kind="primary"], .stDownloadButton button, .stFormSubmitButton button {
  min-height: 3rem; font-weight: 700;
}
.st-key-result { background: #fff; border: 1px solid #D9DAE3; border-radius: 1rem; padding: 1.25rem; }
.st-key-result img, [class*="st-key-thumb_"] img { border: 1px solid #D9DAE3; border-radius: .3rem; }

/* Organize pages */
.st-key-pages {
  display: grid !important; gap: .8rem;
  grid-template-columns: repeat(auto-fill, minmax(172px, 1fr));
}
[class*="st-key-thumb_"] { background: #fff; border: 1px solid #D9DAE3; border-radius: .8rem; padding: .7rem; }
[class*="st-key-thumb_"] .stButton button { padding: .2rem .45rem; min-height: 2.2rem; }

.st-key-login { max-width: 400px; margin: 8vh auto 0; }
@media (max-width: 640px) {
  .block-container { padding-left: 1rem; padding-right: 1rem; }
  [class*="st-key-grid_"] { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }
  [class*="st-key-card_"] { padding: .85rem; }
  .st-key-topbar { gap: .4rem; }
  .st-key-topbar button { padding-left: .6rem; padding-right: .6rem; }
  .st-key-topbar .st-key-go_home button { padding-left: 0; }
  .st-key-pages { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  [data-testid="stFileUploaderDropzone"] { min-height: 160px; }
}
@media (prefers-reduced-motion: reduce) { [class*="st-key-card_"] { transition: none; } }
"""


def inject_css() -> None:
    """Add the stylesheet to the page."""
    st.markdown(_css(), unsafe_allow_html=True)


# ---------------------------------------------------------------- navigation

def go(slug: str | None) -> None:
    """Open a tool (or home with None). Leaving a tool always wipes its files."""
    clear_files()
    st.session_state["tool"] = slug


def topbar() -> None:
    """Home link, Clear all files, Log out."""
    with st.container(key="topbar", horizontal=True, vertical_alignment="center", wrap=False):
        st.button("PDF Toolkit", key="go_home", type="tertiary", on_click=go, args=(None,))
        st.space("stretch")
        st.button("Clear all files", key="clear_all", icon=":material/delete_sweep:",
                  on_click=clear_files)
        if auth.REQUIRE_LOGIN:
            st.button("Log out", key="logout", icon=":material/logout:",
                      on_click=auth.logout)


def home() -> None:
    """Grid of tool cards, grouped by category."""
    st.title("Every PDF tool, in one place", anchor=False)
    st.caption(f":material/lock: {PRIVACY_NOTE}")
    for category in CATEGORIES:
        st.subheader(category, anchor=False)
        with st.container(key=f"grid_{category.lower()}"):
            for tool in TOOLS:
                if tool.category == category:
                    _card(tool)


def _card(tool: Tool) -> None:
    lacking = missing(tool.needs)
    # Only constants from tools/__init__.py go into this HTML, never user input.
    html = (
        f'<span class="tool-icon" aria-hidden="true">{tool.icon}</span>'
        f'<p class="tool-name">{tool.name}</p><p class="tool-desc">{tool.description}</p>'
    )
    if lacking:
        html += f'<p class="tool-off">Unavailable. Not installed: {", ".join(lacking)}.</p>'
    with st.container(key=f"card_{'off_' if lacking else ''}{tool.slug}"):
        st.markdown(html, unsafe_allow_html=True)
        if not lacking:
            st.button(f"Open {tool.name}", key=f"open_{tool.slug}", on_click=go, args=(tool.slug,))


# ---------------------------------------------------------------- upload

def upload(types: list[str], multiple: bool = False, check: bool = True) -> list[Upload]:
    """Big drop area. Returns valid files only; problems are shown to the user."""
    files = st.file_uploader(
        "Drop your files here" if multiple else "Drop your file here",
        type=types, accept_multiple_files=multiple, key=k("upload"),
        max_upload_size=MAX_MB, on_change=clear_work,
    )
    st.caption(f":material/lock: {PRIVACY_NOTE}")
    files = files if isinstance(files, list) else [files] if files else []
    if sum(f.size for f in files) > MAX_MB * 1024**2:
        raise UserError(f"These files are larger than {MAX_MB} MB in total. Use fewer or smaller files.")
    good = []
    for file in files:
        ext = file.name.rsplit(".", 1)[-1].lower()
        data = file.getvalue()
        if not data:
            st.error(f"{_plain(file.name)} is empty.")
        elif ext not in types or (check and not looks_like(data, ext)):
            st.error(f"{_plain(file.name)} is not a valid {ext.upper()} file.")
        else:
            good.append(Upload(file.file_id, file.name, data))
    return good


def upload_pdf(allow_locked: bool = False, check: bool = True) -> Upload | None:
    """Upload one PDF. Password-protected files are refused unless allowed."""
    files = upload(["pdf"], check=check)
    if not files:
        return None
    if check and not allow_locked:
        with pdf.open_doc(files[0].data) as doc:
            st.caption(f"{doc.page_count} page(s), {human_size(len(files[0].data))}")
    return files[0]


def _plain(text: str) -> str:
    """Show a file name literally inside Markdown."""
    return "`" + text.replace("`", "'") + "`"


def order_files(files: list[Upload], thumb: Callable[[bytes], bytes]) -> list[Upload]:
    """Let the user reorder uploads with up/down buttons."""
    by_id = {f.id: f for f in files}
    saved: list[str] = st.session_state.get("work_order", [])
    order = [i for i in saved if i in by_id] + [i for i in by_id if i not in saved]
    st.session_state["work_order"] = order
    thumbs: dict[str, bytes | None] = st.session_state.setdefault("work_thumbs", {})

    def move(index: int, step: int) -> None:
        order[index], order[index + step] = order[index + step], order[index]
        st.session_state["work_order"] = order
        st.session_state.pop("work_result", None)

    for pos, file_id in enumerate(order):
        file = by_id[file_id]
        if file_id not in thumbs:
            try:
                thumbs[file_id] = thumb(file.data)
            except UserError as exc:
                raise UserError(f"{_plain(file.name)}: {exc}") from None
        with st.container(horizontal=True, vertical_alignment="center", border=True, wrap=False,
                          key=f"thumb_row_{pos}"):
            st.image(thumbs[file_id], width=44, alt="")
            st.text(f"{pos + 1}. {file.name}\n{human_size(len(file.data))}", width="stretch")
            st.button("", key=f"up_{pos}", icon=":material/arrow_upward:", help="Move up",
                      disabled=pos == 0, on_click=move, args=(pos, -1))
            st.button("", key=f"down_{pos}", icon=":material/arrow_downward:", help="Move down",
                      disabled=pos == len(order) - 1, on_click=move, args=(pos, 1))
    return [by_id[i] for i in order]


# ---------------------------------------------------------------- process + result

def process(label: str, job: Callable[[], Result], spinner: str = "Working on it...") -> None:
    """Primary button that runs `job` and keeps its Result until it is downloaded."""
    if not st.button(label, type="primary", width="stretch", key="process"):
        return
    st.session_state.pop("work_result", None)
    try:
        with st.spinner(spinner):
            st.session_state["work_result"] = job()
    except UserError as exc:
        st.error(str(exc))
    except Exception as exc:
        report(exc)
    auth.touch()  # a long job is not idle time


def report(exc: Exception) -> None:
    """Friendly message; only the error's type is logged, never its text."""
    log.error("Processing failed: %s", type(exc).__name__)
    st.error(GENERIC_ERROR)


def pdf_result(data: bytes, name: str, message: str = "Your PDF is ready.", warning: str = "") -> Result:
    """Result for a PDF, with a page-1 preview."""
    with pdf.open_doc(data) as doc:
        return Result(data, name, message=message, warning=warning, preview=pdf.thumbnail(doc))


def show_result() -> None:
    """Preview and download button. Downloading wipes everything from the session."""
    result: Result | None = st.session_state.get("work_result")
    if result is None:
        return
    with st.container(key="result"):
        st.success(result.message, icon=":material/check_circle:")
        if result.warning:
            st.warning(result.warning)
        if result.preview:
            st.image(result.preview, width=220, caption="Preview of page 1", alt="Preview of page 1")
        st.download_button(
            f"Download ({human_size(len(result.data))})", result.data, file_name=result.name,
            mime=result.mime, type="primary", icon=":material/download:", width="stretch",
            on_click=_served,
        )
        st.caption("Your files are cleared from the app as soon as you download.")


def _served() -> None:
    clear_files()
    st.toast("Download started. Your files were cleared.")
