"""Merge PDF."""
from __future__ import annotations

import io

import streamlit as st
from pypdf import PdfWriter

import ui
from utils import pdf
from utils.files import output_name


def merge(files: list[bytes]) -> bytes:
    """Join PDFs in order, keeping bookmarks."""
    writer = PdfWriter()
    for data in files:
        # pypdf is strict about damaged files; a pass through qpdf cleans them up first.
        with pdf.open_pike(data) as clean:
            writer.append(io.BytesIO(pdf.save_pike(clean)))
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _thumb(data: bytes) -> bytes:
    with pdf.open_doc(data) as doc:
        return pdf.thumbnail(doc, width=88)


def render() -> None:
    """Tool page."""
    files = ui.upload(["pdf"], multiple=True)
    if not files:
        return
    if len(files) < 2:
        st.info("Add at least one more PDF.")
        return
    left, right = ui.split_view()
    with left:
        ordered = ui.order_files(files, _thumb)
    with right:
        st.markdown("Use the arrows to set the order. The first file comes first.")
        ui.process("Merge PDFs", lambda: ui.pdf_result(
            merge([f.data for f in ordered]), output_name(ordered[0].name, "merged"),
            f"{len(ordered)} files merged."))
