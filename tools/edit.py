"""Edit PDF: add text, images, highlights, boxes and covers."""
from __future__ import annotations

import streamlit as st

import canvas
import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name
from utils.images import to_png
from utils.overlay import Item, apply
from utils.state import k

KINDS = {"Text": "text", "Image": "image", "Highlight": "highlight", "Outline box": "box", "Cover": "cover"}
COLORS = {"text": "#000000", "highlight": "#FFE100", "box": "#D92D20", "cover": "#FFFFFF"}
DEFAULT_BOX = [0.3, 0.42, 0.7, 0.52]


def edit(data: bytes, items: list[Item]) -> bytes:
    """Apply all items to the PDF."""
    with pdf.open_doc(data) as doc:
        apply(doc, items)
        return pdf.save_doc(doc)


def preview(data: bytes, items: list[Item], page: int) -> bytes:
    """One page with its items, as JPEG."""
    with pdf.open_doc(data) as doc:
        apply(doc, items, page)
        return pdf.thumbnail(doc, page, 900)


def _undo() -> None:
    st.session_state["work_items"].pop()
    st.session_state.pop("work_result", None)


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    items: list[Item] = st.session_state.setdefault("work_items", [])
    left, right = ui.split_view()
    with left:
        page, _ = ui.page_picker(file)
        st.caption("Drag on the page to choose where the next item goes.")
        # The item count is part of the key, so the box disappears once an item is added.
        boxes = canvas.page_boxes(preview(file.data, items, page), k(f"edit_{page}_{len(items)}"))
    with right:
        kind = KINDS[st.radio("Add", list(KINDS), horizontal=True)]
        text, size, image = "", 14.0, b""
        if kind == "text":
            text = st.text_area("Text", key=k("edit_text"))
            size = float(st.number_input("Font size", 6, 120, 14))
        elif kind == "image":
            picture = st.file_uploader("Image", ["png", "jpg", "jpeg"], key=k("edit_image"), max_upload_size=20)
            image = picture.getvalue() if picture else b""
        color = "#000000"
        if kind in COLORS:
            color = st.color_picker("Color", COLORS[kind], key=f"edit_color_{kind}")
        if kind == "cover":
            st.caption("A cover only hides content. Use Redact PDF to remove it for good.")
        if st.button("Add to page", icon=":material/add:", width="stretch", key="add_item"):
            if kind == "text" and not text.strip():
                raise UserError("Type the text first.")
            if kind == "image" and not image:
                raise UserError("Choose an image first.")
            box = tuple((boxes or [DEFAULT_BOX])[0])
            items.append(Item(page, kind, box, text, size, color, image=to_png(image) if image else b""))
            st.session_state.pop("work_result", None)
            st.rerun()
        if items:
            st.caption(f"{len(items)} item(s) added")
            st.button("Undo last", icon=":material/undo:", on_click=_undo, key="undo_item")

        def job() -> ui.Result:
            if not items:
                raise UserError("Add at least one item first.")
            return ui.pdf_result(edit(file.data, items), output_name(file.name, "edited"))

        ui.process("Save PDF", job)
