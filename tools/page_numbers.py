"""Add page numbers."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.stamp import stamp_text

POSITIONS = ["Bottom center", "Bottom right", "Bottom left", "Top center", "Top right", "Top left"]


def add_numbers(data: bytes, position: str, size: float, start: int) -> bytes:
    """Number every page, beginning with `start`."""
    with pdf.open_doc(data) as doc:
        for number, page in enumerate(doc, start):
            stamp_text(page, str(number), position, size)
        return pdf.save_doc(doc)


def render() -> None:
    """Tool page."""
    files = ui.upload_pdfs()
    if not files:
        return
    with ui.workspace(files):
        position = st.selectbox("Position", POSITIONS)
        a, b = st.columns(2)
        size = a.number_input("Font size", 6, 72, 12)
        start = b.number_input("Start number", 0, 100_000, 1)
        ui.process("Add page numbers", lambda: ui.batch(
            files, lambda data: add_numbers(data, position, size, int(start)), "numbered"))
