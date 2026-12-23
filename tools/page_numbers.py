"""Add page numbers."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.files import output_name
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
    file = ui.upload_pdf()
    if file is None:
        return
    a, b, c = st.columns(3)
    position = a.selectbox("Position", POSITIONS)
    size = b.number_input("Font size", 6, 72, 12)
    start = c.number_input("Start number", 0, 100_000, 1)
    ui.process("Add page numbers", lambda: ui.pdf_result(
        add_numbers(file.data, position, size, int(start)), output_name(file.name, "numbered")))
