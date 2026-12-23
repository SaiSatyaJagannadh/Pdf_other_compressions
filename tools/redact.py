"""Redact PDF: remove text and areas for good."""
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


def redact(data: bytes, boxes: dict[int, list[list[float]]], phrases: list[str]) -> tuple[bytes, int]:
    """Black out boxes (page -> fractions) and every match of the phrases. Returns (pdf, count)."""
    total = 0
    with pdf.open_doc(data) as doc:
        for number, page in enumerate(doc):
            if not page.is_wrapped:
                page.wrap_contents()
            areas = [page_rect(page, box) for box in boxes.get(number, [])]
            for phrase in phrases:
                areas += page.search_for(phrase)
            for area in areas:
                page.add_redact_annot(area, fill=(0, 0, 0))
            if areas:
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=1)
            total += len(areas)
        if total:
            doc.set_metadata({})  # titles and XMP often repeat what was redacted
            doc.del_xml_metadata()
        return pdf.save_doc(doc), total


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    saved: dict[int, list[list[float]]] = st.session_state.setdefault("work_boxes", {})
    left, right = ui.split_view()
    with left:
        page, _ = ui.page_picker(file)
        st.caption("Drag over everything you want to remove. Boxes are kept when you change page.")
        with pdf.open_doc(file.data) as doc:
            image = pdf.thumbnail(doc, page, 900)
        saved[page] = canvas.page_boxes(image, k(f"redact_{page}"), saved.get(page), multiple=True)
    with right:
        text = st.text_area("Words or phrases to remove everywhere (one per line)", key=k("redact_text"))
        st.caption(f"{sum(len(b) for b in saved.values())} area(s) drawn")

        def job() -> ui.Result:
            phrases = [line.strip() for line in text.splitlines() if line.strip()]
            if not phrases and not any(saved.values()):
                raise UserError("Draw an area on the page or type the words to remove.")
            data, count = redact(file.data, saved, phrases)
            if not count:
                raise UserError("Those words were not found. For a scan, draw areas on the page instead.")
            return ui.pdf_result(
                data, output_name(file.name, "redacted"), f"Removed {count} area(s) for good.",
                "Check every page before sharing. Words inside pictures or split across lines are not "
                "found by the text search.")

        ui.process("Redact PDF", job)
