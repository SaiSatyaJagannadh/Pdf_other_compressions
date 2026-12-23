"""Organize pages: thumbnails with rotate, delete, reorder and extract."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name
from utils.ranges import parse_pages
from utils.state import k

PER_VIEW = 24


def _changed(pages: list[dict[str, int]]) -> None:
    st.session_state["work_pages"] = pages
    st.session_state.pop("work_result", None)


def _move(pos: int, step: int) -> None:
    pages = st.session_state["work_pages"]
    pages[pos], pages[pos + step] = pages[pos + step], pages[pos]
    _changed(pages)


def _rotate(pos: int) -> None:
    pages = st.session_state["work_pages"]
    pages[pos]["angle"] = (pages[pos]["angle"] + 90) % 360
    _changed(pages)


def _delete(pos: int) -> None:
    pages = st.session_state["work_pages"]
    del pages[pos]
    _changed(pages)


def _toggle(pos: int, key: str) -> None:
    pages = st.session_state["work_pages"]
    pages[pos]["picked"] = int(st.session_state[key])
    _changed(pages)


def _reorder(count: int) -> None:
    """Apply a typed order such as '3,1,2,5-9'. Pages left out are removed."""
    try:
        wanted = parse_pages(st.session_state[k("order_text")], count)
    except UserError as exc:
        st.session_state["work_order_error"] = str(exc)
        return
    st.session_state.pop("work_order_error", None)
    old = {p["src"]: p for p in st.session_state["work_pages"]}
    _changed([old.get(i, {"src": i, "angle": 0, "picked": 0}) for i in wanted])


def _reset() -> None:
    st.session_state.pop("work_pages", None)
    st.session_state.pop("work_result", None)
    st.session_state.pop("work_order_error", None)


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    left, right = ui.split_view()
    with pdf.open_doc(file.data) as doc:
        count = doc.page_count
        pages = st.session_state.setdefault(
            "work_pages", [{"src": i, "angle": 0, "picked": 0} for i in range(count)])
        with left:
            if not pages:
                st.warning("You deleted every page. Use Reset to start again.")
            views = max(len(pages) - 1, 0) // PER_VIEW + 1
            view = 1
            if views > 1:
                view = int(st.number_input(f"Thumbnail screen (1 to {views})", 1, views, 1))
            thumbs: dict[tuple[int, int], bytes] = st.session_state.setdefault("work_thumbs", {})
            with st.container(key="pages"):
                for pos in range((view - 1) * PER_VIEW, min(view * PER_VIEW, len(pages))):
                    _thumb_card(doc, pages, pos, thumbs)

    with right:
        st.text_input("Type a page order (optional)", placeholder="3,1,2,5-9", key=k("order_text"),
                      help="Uses the original page numbers. Pages you leave out are removed.")
        with st.container(horizontal=True):
            st.button("Apply order", on_click=_reorder, args=(count,))
            st.button("Reset", icon=":material/restart_alt:", on_click=_reset)
        if error := st.session_state.get("work_order_error"):
            st.error(error)
        picked = [p for p in pages if p["picked"]]
        choice = "All pages"
        if picked:
            choice = st.radio("Save", [choice, f"Only the {len(picked)} ticked page(s)"])
        else:
            st.caption("Tick pages to extract only those.")
        extracting = choice.startswith("Only")

        def job() -> ui.Result:
            chosen = picked if extracting else pages
            if not chosen:
                raise UserError("There are no pages left to save. Use Reset to start again.")
            with pdf.open_pike(file.data) as src:
                data = pdf.build(src, ((p["src"], p["angle"]) for p in chosen))
            return ui.pdf_result(data, output_name(file.name, "extracted" if extracting else "organized"),
                                 f"Saved {len(chosen)} page(s).")

        ui.process("Save PDF", job)


def _thumb_card(doc, pages: list[dict[str, int]], pos: int, thumbs: dict) -> None:
    page = pages[pos]
    cache_key = (page["src"], page["angle"])
    if cache_key not in thumbs:
        target = doc[page["src"]]
        original = target.rotation
        target.set_rotation((original + page["angle"]) % 360)
        thumbs[cache_key] = pdf.thumbnail(doc, page["src"], 200)
        target.set_rotation(original)
    label = f"Page {page['src'] + 1}"
    with st.container(key=f"thumb_page_{pos}"):
        st.image(thumbs[cache_key], width="stretch", alt=label)
        tick = f"tick_{page['src']}"
        st.checkbox(label, value=bool(page["picked"]), key=tick, on_change=_toggle, args=(pos, tick))
        with st.container(horizontal=True, wrap=False, gap="xsmall"):
            st.button("", key=f"left_{pos}", icon=":material/arrow_back:", help="Move earlier",
                      disabled=pos == 0, on_click=_move, args=(pos, -1))
            st.button("", key=f"right_{pos}", icon=":material/arrow_forward:", help="Move later",
                      disabled=pos == len(pages) - 1, on_click=_move, args=(pos, 1))
            st.button("", key=f"turn_{pos}", icon=":material/rotate_right:", help="Rotate 90°",
                      on_click=_rotate, args=(pos,))
            st.button("", key=f"del_{pos}", icon=":material/delete:", help="Delete page",
                      on_click=_delete, args=(pos,))
