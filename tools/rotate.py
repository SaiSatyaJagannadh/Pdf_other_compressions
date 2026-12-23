"""Rotate PDF."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.files import output_name
from utils.ranges import parse_pages


def rotate(data: bytes, angle: int, pages: list[int] | None = None) -> bytes:
    """Turn the given zero-based pages (default: all) clockwise."""
    with pdf.open_pike(data) as doc:
        for index in range(len(doc.pages)) if pages is None else pages:
            doc.pages[index].rotate(angle, relative=True)
        return pdf.save_pike(doc)


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with pdf.open_doc(file.data) as doc:
        count = doc.page_count
    angle = st.radio("Turn clockwise by", [90, 180, 270], format_func=lambda a: f"{a}°", horizontal=True)
    scope = st.radio("Pages", ["All pages", "Selected pages"], horizontal=True)
    text = ""
    if scope == "Selected pages":
        text = st.text_input("Pages to rotate", placeholder="1-3,5")
    ui.process("Rotate PDF", lambda: ui.pdf_result(
        rotate(file.data, angle, parse_pages(text, count) if scope == "Selected pages" else None),
        output_name(file.name, "rotated")))
