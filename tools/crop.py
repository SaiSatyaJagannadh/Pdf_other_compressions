"""Crop PDF."""
from __future__ import annotations

import pymupdf
import streamlit as st

import canvas
import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name
from utils.overlay import page_rect
from utils.state import k

MM = 72 / 25.4


def crop(data: bytes, box: list[float], pages: list[int] | None = None) -> bytes:
    """Keep only `box` (fractions of the visible page) on the given pages (default: all)."""
    with pdf.open_doc(data) as doc:
        for index in range(doc.page_count) if pages is None else pages:
            page = doc[index]
            keep = page_rect(page, box)
            if keep.width < 10 or keep.height < 10:
                raise UserError("The area to keep is too small.")
            page.set_cropbox((keep + pymupdf.Rect(page.cropbox_position, page.cropbox_position))
                             & pymupdf.Rect(0, 0, *page.mediabox_size))
        return pdf.save_doc(doc)


def margins_to_box(width: float, height: float, margins: tuple[float, float, float, float]) -> list[float]:
    """Left, top, right, bottom margins in points -> fractions to keep."""
    left, top, right, bottom = margins
    if left + right >= width or top + bottom >= height:
        raise UserError("The margins are larger than the page.")
    return [left / width, top / height, 1 - right / width, 1 - bottom / height]


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    left, right = ui.split_view()
    with right:
        mode = st.radio("Crop by", ["Drawing an area", "Margins"], horizontal=True)
        scope = st.radio("Apply to", ["All pages", "This page only"], horizontal=True)
    with left:
        page, _ = ui.page_picker(file)
        with pdf.open_doc(file.data) as doc:
            image, size = pdf.thumbnail(doc, page, 900), doc[page].rect
        if mode == "Margins":
            st.image(image, width="stretch", alt=f"Page {page + 1}")
        else:
            st.caption("Drag over the part you want to keep.")
            boxes = canvas.page_boxes(image, k(f"crop_{page}"))
    with right:
        margins = (0.0, 0.0, 0.0, 0.0)
        if mode == "Margins":
            a, b = st.columns(2)
            margins = tuple(col.number_input(f"{side} (mm)", 0.0, 1000.0, 10.0) * MM for col, side in
                            ((a, "Left"), (b, "Top"), (a, "Right"), (b, "Bottom")))
        st.caption("Cropping hides the outer area. Use Redact PDF to remove content for good.")

        def job() -> ui.Result:
            if mode == "Margins":
                box = margins_to_box(size.width, size.height, margins)
            elif boxes:
                box = boxes[0]
            else:
                raise UserError("Drag over the part of the page you want to keep.")
            pages = None if scope == "All pages" else [page]
            return ui.pdf_result(crop(file.data, box, pages), output_name(file.name, "cropped"))

        ui.process("Crop PDF", job)
