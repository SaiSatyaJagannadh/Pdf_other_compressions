"""HTML file or code to PDF. Web addresses are not fetched, so nothing leaves the server."""
from __future__ import annotations

import io
import re

import pymupdf
import streamlit as st

import ui
from tools.image_to_pdf import A4, LETTER
from utils import pdf
from utils.errors import UserError
from utils.files import output_name
from utils.state import k

MAX_PAGES = 1000
SIZES = {"A4": A4, "Letter": LETTER}


def html_to_pdf(html: str, size: tuple[float, float] = A4, landscape: bool = False, margin: float = 40) -> bytes:
    """Lay out HTML and basic CSS on pages. Scripts and remote pictures are ignored."""
    html = re.sub(r"(?is)<(script|noscript|iframe)\b.*?</\1\s*>", "", html)
    if not re.sub(r"(?s)<[^>]*>", "", html).strip():
        raise UserError("There is no text in this HTML.")
    width, height = sorted(size, reverse=landscape)
    area = pymupdf.Rect(margin, margin, width - margin, height - margin)
    buf = io.BytesIO()
    try:
        story, writer, more = pymupdf.Story(html), pymupdf.DocumentWriter(buf), 1
        for _ in range(MAX_PAGES):
            device = writer.begin_page(pymupdf.Rect(0, 0, width, height))
            more, _ = story.place(area)
            story.draw(device)
            writer.end_page()
            if not more:
                break
        writer.close()
    except Exception:
        raise UserError("This HTML could not be converted. Try simpler HTML.") from None
    if more:
        raise UserError(f"This HTML is longer than {MAX_PAGES} pages.")
    with pdf.open_doc(buf.getvalue()) as doc:
        return pdf.save_doc(doc)


def render() -> None:
    """Tool page."""
    source = st.pills("Source", ["HTML file", "Paste HTML"], default="HTML file", required=True,
                      label_visibility="collapsed")
    if source == "HTML file":
        files = ui.upload(["html", "htm"])
        if not files:
            return
        name, html = files[0].name, files[0].data.decode("utf-8", "replace")
    else:
        name, html = "page.html", st.text_area("HTML code", height=260, key=k("html_code"))
    with st.container(key="panel"):
        a, b = st.columns(2)
        size = a.selectbox("Page size", list(SIZES))
        landscape = b.selectbox("Orientation", ["Portrait", "Landscape"]) == "Landscape"
        st.caption("Text, headings, tables and basic styles are kept. Scripts, web fonts and pictures from the "
                   "internet are left out.")
        ui.process("Convert to PDF", lambda: ui.pdf_result(
            html_to_pdf(html, SIZES[size], landscape), output_name(name, "")))
