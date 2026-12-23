"""Look and feel, plus the upload -> process -> download helpers every tool uses."""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import uuid4

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

import activity
import auth
from tools import BY_SLUG, CATEGORIES, TOOLS, Tool
from utils import pdf
from utils.errors import UserError
from utils.files import human_size, looks_like, output_name, zip_files
from utils.state import clear_files, clear_work, k
from utils.system import missing

MAX_MB = 200
MAX_PREVIEWS = 6
DEFAULT_TOP = ["compress", "merge", "pdf_to_word", "image_to_pdf"]
CONTINUE = ("compress", "sign", "watermark", "page_numbers", "organize", "protect")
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
    id: str = field(default_factory=lambda: uuid4().hex)  # one history entry per result


# ---------------------------------------------------------------- styling

def _css() -> str:
    """Stylesheet. Not cached: a cached copy survives a redeploy and hides style changes."""
    accents = "\n".join(f".icon-{t.slug} {{ background: {t.color}; }}" for t in TOOLS)
    return f"<style>{_BASE_CSS}{accents}</style>"


_BASE_CSS = """
.block-container { max-width: 1240px; padding-top: 0; padding-bottom: 2rem; }
/* On Streamlit Cloud this header lies on top of the navigation bar and swallows every click. */
[data-testid="stHeader"] { display: none; }
/* Its "running" sign is replaced by a loading bar, so a slow page never looks stuck. */
[data-testid="stApp"][data-test-script-state="running"]::before {
  content: ""; position: fixed; z-index: 1000001; top: 0; left: 0; height: 3px; width: 35%; background: #D92D20;
  opacity: 0; animation: loading 1.1s ease-in-out .3s infinite;
}
@keyframes loading { from { left: -35%; opacity: 1; } to { left: 100%; opacity: 1; } }

[data-testid="stHeaderActionElements"] { display: none; }
/* Streamlit 1.69 loses a typed password when Tab moves to its "show password" button, so there is none. */
[data-testid="stTextInput"] button { display: none; }
[data-testid="stLayoutWrapper"]:has(> .st-key-topbar) { position: sticky; top: 0; z-index: 1000; margin-top: -1rem; }

/* Navigation bar, full width */
.st-key-topbar {
  position: sticky; top: 0; z-index: 1000; background: #fff; border-bottom: 1px solid #D9DAE3;
  margin: 0 calc(50% - 50vw); padding: .55rem max(1.5rem, calc(50vw - 610px)); width: 100vw !important; max-width: none !important; gap: 1.1rem;
}
.st-key-topbar button { white-space: nowrap; border-color: transparent; background: transparent; min-height: 2.6rem; }
.st-key-topbar button p { font-weight: 600; font-size: .92rem; }
.st-key-topbar button:hover { color: #D92D20; }
.st-key-topbar .st-key-go_home button { padding-left: 0; margin-right: 1rem; }
.st-key-topbar .st-key-go_home button p { font-size: 1.3rem; font-weight: 800; letter-spacing: -.01em; }
.st-key-topbar .st-key-go_home [data-testid="stIconMaterial"] { color: #D92D20; font-size: 1.7rem; }
.st-key-topbar .st-key-clear_all button { border-color: #D9DAE3; }
[data-testid="stPopoverBody"] { max-height: 75vh; min-width: min(300px, 90vw); }
[data-testid="stPopoverBody"] button { justify-content: flex-start; padding: .15rem 0; min-height: 2rem; }

/* Headings */
.page-head { text-align: center; padding: 2rem 0 .6rem; }
.page-head h1 { font-size: clamp(1.75rem, 4vw, 2.6rem); line-height: 1.15; font-weight: 700; padding: 0; color: #2B2C38; }
.page-head p { font-size: clamp(1rem, 2vw, 1.25rem); color: #4B4D5E; margin: .6rem auto 0; max-width: 46rem; }
.st-key-category { align-items: center; padding-bottom: .8rem; }
.st-key-category [role="radiogroup"], .st-key-category [data-testid="stButtonGroup"] > div { justify-content: center; }

.st-key-category { padding-top: .8rem; }
.st-key-category button { padding: .35rem 1rem; min-height: 2.2rem; background: #fff; }
.st-key-category button p { font-weight: 600; font-size: .95rem; }
.st-key-category button[aria-checked="true"], .st-key-category button[kind="pillsActive"] { background: #2B2C38; border-color: #2B2C38; color: #fff; }

[data-testid="stLayoutWrapper"]:has(> .st-key-tracker) { position: absolute; }
h2.grid-title { font-size: 1.35rem !important; font-weight: 700; color: #2B2C38; padding: .4rem 0 0; margin: 0; }

/* Home grid */
.st-key-grid > div { height: 100%; }
.st-key-grid {
  display: grid !important; gap: 1rem; grid-template-columns: repeat(4, minmax(0, 1fr));
}
[class*="st-key-card_"] {
  position: relative; background: #fff; border: 1px solid #D9DAE3; border-radius: .9rem; padding: 1.5rem;
  height: 100%; min-height: 200px; transition: border-color .15s, box-shadow .15s;
}
[class*="st-key-card_"]:not([class*="st-key-card_off_"]):hover { border-color: #A9ABBA; box-shadow: 0 6px 18px rgba(34,35,46,.10); }
[class*="st-key-card_"]:has(button:focus-visible) { outline: 3px solid #D92D20; outline-offset: 2px; }
.tool-icon {
  display: inline-flex; align-items: center; justify-content: center; width: 2.75rem; height: 2.75rem;
  border-radius: .45rem; color: #fff; font-family: "Material Symbols Rounded"; font-size: 1.7rem; line-height: 1;
  font-feature-settings: "liga"; -webkit-font-smoothing: antialiased; user-select: none;
}
.tool-icon.label { font-family: inherit; font-weight: 800; font-size: 1.4rem; }
.tool-icon.label.long { font-size: .8rem; }
p.tool-name { font-weight: 600; font-size: 1.25rem !important; line-height: 1.3; margin: .9rem 0 .35rem; color: #2B2C38; }
p.tool-desc { font-size: .92rem !important; line-height: 1.45; color: #5B5D6E; margin: 0; }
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

/* Upload: one big button, the area around it accepts drops */
[class*="st-key-drop_"] [data-testid="stFileUploaderDropzone"] {
  border: 2px dashed transparent; border-radius: 1rem; background: transparent; padding: 1.2rem;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: .8rem; text-align: center;
}
[class*="st-key-drop_"] [data-testid="stFileUploaderDropzone"]:hover { border-color: #B4B6C6; }
[class*="st-key-drop_"] [data-testid="stFileUploaderDropzone"] > * {
  flex: 0 0 auto !important; height: auto !important; justify-content: center; text-align: center;
}
[class*="st-key-drop_"] [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"] {
  background: #D92D20; border-color: #D92D20; color: #fff; min-height: 5rem; width: min(330px, 78vw);
  border-radius: .8rem; box-shadow: 0 3px 8px rgba(34,35,46,.18);
}
[class*="st-key-drop_"] [data-testid="stFileUploaderDropzone"] button[data-testid="stBaseButton-secondary"]:hover { background: #B42318; }
[class*="st-key-drop_"] button[data-testid="stBaseButton-secondary"] p { font-size: 0; }
[class*="st-key-drop_"] button[data-testid="stBaseButton-secondary"] p::after { font-size: 1.45rem; font-weight: 600; content: "Select files"; }
.st-key-drop_pdf button[data-testid="stBaseButton-secondary"] p::after { content: "Select PDF file"; }
.st-key-drop_pdfs button[data-testid="stBaseButton-secondary"] p::after { content: "Select PDF files"; }
[class*="st-key-drop_"] [data-testid="stCaptionContainer"] { text-align: center; }

/* Workspace: files on the left, options on the right */
.st-key-panel { background: #fff; border: 1px solid #D9DAE3; border-radius: 1rem; padding: 1.4rem; }
.st-key-previews, .st-key-pages {
  display: grid !important; gap: .9rem; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); align-items: start;
}
.st-key-pages { grid-template-columns: repeat(auto-fill, minmax(172px, 1fr)); }
[class*="st-key-thumb_"] { background: #fff; border: 1px solid #D9DAE3; border-radius: .8rem; padding: .7rem; }
[class*="st-key-thumb_"] img, .st-key-result img { border: 1px solid #D9DAE3; border-radius: .3rem; }
[class*="st-key-thumb_"] .stButton button { padding: .2rem .45rem; min-height: 2.2rem; }
.stButton button[kind="primary"], .stDownloadButton button, .stFormSubmitButton button { min-height: 3.4rem; }
.stButton button[kind="primary"] p, .stDownloadButton button p, .stFormSubmitButton button p { font-size: 1.1rem; font-weight: 700; }
.app-foot { text-align: center; color: #5B5D6E; font-size: .85rem; border-top: 1px solid #D9DAE3; margin-top: 3rem; padding-top: 1rem; }

.st-key-login { max-width: 400px; margin: 8vh auto 0; }
@media (max-width: 1080px) { .st-key-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 820px) {
  .st-key-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }
  [class*="st-key-nav_top_"] { display: none; }
}
@media (max-width: 640px) {
  .block-container { padding-left: 1rem; padding-right: 1rem; }
  .st-key-topbar { padding-left: 1rem; padding-right: 1rem; }
  .st-key-topbar button { padding-left: .4rem; padding-right: .4rem; }
  .st-key-topbar .st-key-go_home button { margin-right: 0; }
  .st-key-topbar .st-key-go_home button p { font-size: 1.05rem; }
  .st-key-topbar .st-key-clear_all p { display: none; }
  [class*="st-key-card_"] { padding: 1rem; min-height: 0; }
  p.tool-name { font-size: 1.05rem !important; }
  .st-key-topbar { gap: .3rem; }
  .st-key-previews > :nth-child(n+3) { display: none; }
  .st-key-pages, .st-key-previews { grid-template-columns: repeat(2, minmax(0, 1fr)); }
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


def _open_from_browser(slug: str) -> None:
    """Same as go(), for names that come from the browser: anything unknown means home."""
    go(slug if slug in BY_SLUG else None)


def track() -> None:
    """Report the open tool and the finished job to the browser. Call after the page was drawn."""
    tool, result = st.session_state.get("tool"), st.session_state.get("work_result")
    tool = tool if tool in BY_SLUG else ""
    done = {"id": result.id, "tool": tool, "note": result.message} if result and tool else None
    activity.track(tool, list(BY_SLUG), st.session_state.setdefault("sid", uuid4().hex), done, _open_from_browser)


def _nav_button(tool: Tool, prefix: str) -> None:
    st.button(tool.name, key=f"{prefix}_{tool.slug}", type="tertiary", on_click=go, args=(tool.slug,),
              disabled=bool(missing(tool.needs)))


def topbar() -> None:
    """Home link, main tools, menus and Clear all files. The menu keys change on every page, which closes them."""
    with st.container(key="topbar", horizontal=True, vertical_alignment="center", wrap=False):
        st.button("PDF Toolkit", key="go_home", type="tertiary", icon=":material/picture_as_pdf:",
                  on_click=go, args=(None,))
        for slug in ("compress", "merge", "split"):
            _nav_button(BY_SLUG[slug], "nav_top")
        with st.container(key="nav_top_convert", width="content"), st.popover("Convert PDF", type="tertiary", key=k("menu_convert")):
            for tool in TOOLS:
                if tool.category == "Convert PDF":
                    _nav_button(tool, "nav_convert")
        with st.popover("All PDF tools", type="tertiary", key=k("menu_all")):
            for category in CATEGORIES:
                st.caption(category)
                for tool in TOOLS:
                    if tool.category == category:
                        _nav_button(tool, "nav_all")
        st.space("stretch")
        st.button("Clear all files", key="clear_all", icon=":material/delete_sweep:",
                  help="Remove every file from this session now", on_click=clear_files)
        if auth.REQUIRE_LOGIN:
            st.button("Log out", key="logout", icon=":material/logout:", on_click=auth.logout)


def heading(title: str, text: str) -> None:
    """Centered page title. Call with constants only: this is raw HTML."""
    st.markdown(f'<div class="page-head"><h1>{title}</h1><p>{text}</p></div>', unsafe_allow_html=True)


def footer() -> None:
    """Privacy note at the end of every page."""
    st.markdown(f'<div class="app-foot">{PRIVACY_NOTE}</div>', unsafe_allow_html=True)


def home() -> None:
    """Category filter and grid of tool cards."""
    heading("Every PDF tool, in one place",
            "Merge, split, compress, convert, edit, sign and protect. "
            "Your files are deleted as soon as you download the result.")
    with st.container(key="category"):
        chosen = st.pills("Category", ["All", *CATEGORIES], default="All", required=True,
                          label_visibility="collapsed", key="pick_category")
    if chosen == "All":
        activity.dashboard(
            {t.slug: {"name": t.name, "text": t.description, "icon": t.icon, "css": _icon_class(t)}
             for t in TOOLS if not missing(t.needs)}, ["compress"], DEFAULT_TOP, _open_from_browser)
        st.markdown('<h2 class="grid-title">All tools</h2>', unsafe_allow_html=True)
    with st.container(key="grid"):
        for tool in TOOLS:
            if chosen in ("All", tool.category):
                _card(tool)


def _icon_class(tool: Tool) -> str:
    label = "" if not tool.icon.isupper() else " label" if len(tool.icon) == 1 else " label long"
    return f"tool-icon icon-{tool.slug}{label}"


def _card(tool: Tool) -> None:
    lacking = missing(tool.needs)
    # Only constants from tools/__init__.py go into this HTML, never user input.
    html = (
        f'<span class="{_icon_class(tool)}" aria-hidden="true">{tool.icon}</span>'
        f'<p class="tool-name">{tool.name}</p><p class="tool-desc">{tool.description}</p>'
    )
    if lacking:
        html += f'<p class="tool-off">Unavailable. Not installed: {", ".join(lacking)}.</p>'
    with st.container(key=f"card_{'off_' if lacking else ''}{tool.slug}"):
        st.markdown(html, unsafe_allow_html=True)
        if not lacking:
            st.button(f"Open {tool.name}", key=f"open_{tool.slug}", on_click=go, args=(tool.slug,))


# ---------------------------------------------------------------- upload

def upload(types: list[str], multiple: bool = False, check: bool = True,
           label: str = "", name: str = "upload") -> list[Upload]:
    """Big upload button. Returns valid files only; problems are shown to the user."""
    if handed := st.session_state.get("work_handoff"):
        with st.container(horizontal=True, horizontal_alignment="center", vertical_alignment="center"):
            st.text(f"Using {handed.name}", width="content")
            st.button("Use another file", key="drop_handoff", on_click=clear_work)
        return [handed]
    kind = ("pdfs" if multiple else "pdf") if types == ["pdf"] else "files"
    with st.container(key=f"drop_{kind}" if name == "upload" else f"drop_{kind}_{name}"):
        files = st.file_uploader(
            label or "Select files or drop them here", type=types, accept_multiple_files=multiple,
            key=k(name), max_upload_size=MAX_MB, on_change=clear_work,
            label_visibility="visible" if label else "collapsed",
        )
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
        pdf.open_doc(files[0].data).close()
    return files[0]


def upload_pdfs() -> list[Upload]:
    """Upload one or more PDFs to process in one go."""
    files = upload(["pdf"], multiple=True)
    for file in files:
        try:
            pdf.open_doc(file.data).close()
        except UserError as exc:
            raise UserError(f"{_plain(file.name)}: {exc}") from None
    return files


def workspace(files: list[Upload]) -> DeltaGenerator:
    """Previews on the left. Returns the options panel on the right."""
    left, right = split_view()
    shown: list[tuple[Upload, int, str]] = []
    if len(files) == 1:
        try:
            with pdf.open_doc(files[0].data) as doc:
                count = doc.page_count
            shown = [(files[0], i, f"Page {i + 1} of {count}") for i in range(min(count, MAX_PREVIEWS))]
        except UserError:  # locked, damaged or not a PDF: the tool still works, there is just no preview
            pass
    else:
        shown = [(f, 0, f.name) for f in files[:MAX_PREVIEWS * 2]]
    with left, st.container(key="previews"):
        for number, (file, page, caption) in enumerate(shown):
            with st.container(key=f"thumb_view_{number}"):
                if image := _page_thumb(file, page):
                    st.image(image, width="stretch", alt="")
                st.text(caption)
        if not shown:
            st.text(files[0].name)
    with left:
        st.caption(f"{len(files)} file(s), {human_size(sum(len(f.data) for f in files))}")
    return right


def split_view() -> tuple[DeltaGenerator, DeltaGenerator]:
    """Wide working area on the left, white options panel on the right."""
    left, right = st.columns([5, 3], gap="medium")
    return left, right.container(key="panel")


def _page_thumb(file: Upload, page: int) -> bytes | None:
    thumbs = st.session_state.setdefault("work_thumbs", {})
    if (file.id, page) not in thumbs:
        try:
            with pdf.open_doc(file.data) as doc:
                thumbs[file.id, page] = pdf.thumbnail(doc, page)
        except Exception:
            thumbs[file.id, page] = None
    return thumbs[file.id, page]


def page_picker(file: Upload) -> tuple[int, int]:
    """Choose a page. Returns (zero-based page, page count)."""
    with pdf.open_doc(file.data) as doc:
        count = doc.page_count
    if count == 1:
        return 0, 1
    return int(st.number_input(f"Page (1 to {count})", 1, count, 1, key=k(f"page_{file.id}"))) - 1, count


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
    """Primary button that runs `job`, then the result with its download button."""
    if st.button(label, type="primary", width="stretch", key="process", icon=":material/arrow_circle_right:",
                 icon_position="right"):
        _run(job, spinner)
    show_result()


def _run(job: Callable[[], Result], spinner: str) -> None:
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


def batch(files: list[Upload], work: Callable[[bytes], bytes], suffix: str, message: str = "",
          preview: bool = True) -> Result:
    """Run `work` on every file: one PDF comes back as a PDF, several as a ZIP."""
    done: list[tuple[str, bytes]] = []
    for number, file in enumerate(files, 1):
        try:
            data = work(file.data)
        except UserError as exc:
            raise UserError(f"{_plain(file.name)}: {exc}" if len(files) > 1 else str(exc)) from None
        name = output_name(file.name, suffix)
        done.append((name if name not in dict(done) else f"{number}_{name}", data))
    if len(done) > 1:
        return Result(zip_files(done), f"{suffix or 'converted'}_files.zip", "application/zip",
                      message or f"{len(done)} files are ready.")
    name, data = done[0]
    if not preview:
        return Result(data, name, message=message or "Your PDF is ready.")
    return pdf_result(data, name, message or "Your PDF is ready.")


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
        if result.mime == "application/pdf" and result.preview:
            st.markdown("**Continue to**")
            with st.container(horizontal=True, gap="small"):
                for slug in CONTINUE:
                    if slug != st.session_state.get("tool") and not missing(BY_SLUG[slug].needs):
                        st.button(BY_SLUG[slug].name, key=f"next_{slug}", on_click=_continue, args=(slug,))


def _continue(slug: str) -> None:
    """Open another tool with the current result as its input."""
    result: Result = st.session_state["work_result"]
    go(slug)
    st.session_state["work_handoff"] = Upload("handoff", result.name, result.data)


def _served() -> None:
    clear_files()
    st.toast("Download started. Your files were cleared.")
