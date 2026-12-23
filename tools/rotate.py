"""Rotate PDF."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.ranges import parse_pages


def rotate(data: bytes, angle: int, pages: list[int] | None = None) -> bytes:
    """Turn the given zero-based pages (default: all) clockwise."""
    with pdf.open_pike(data) as doc:
        for index in range(len(doc.pages)) if pages is None else pages:
            doc.pages[index].rotate(angle, relative=True)
        return pdf.save_pike(doc)


def render() -> None:
    """Tool page."""
    files = ui.upload_pdfs()
    if not files:
        return
    with ui.workspace(files):
        angle = st.radio("Turn clockwise by", [90, 180, 270], format_func=lambda a: f"{a}°", horizontal=True)
        scope = st.radio("Pages", ["All pages", "Selected pages"], horizontal=True)
        text = ""
        if scope == "Selected pages":
            text = st.text_input("Pages to rotate", placeholder="1-3,5")

        def turn(data: bytes) -> bytes:
            if scope == "All pages":
                return rotate(data, angle)
            with pdf.open_doc(data) as doc:
                pages = parse_pages(text, doc.page_count)
            return rotate(data, angle, pages)

        ui.process("Rotate PDF", lambda: ui.batch(files, turn, "rotated"))
