"""Extract text or images."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name, zip_files


def extract_text(data: bytes) -> str:
    """Text of all pages, separated by page headings. Empty for scans."""
    with pdf.open_doc(data) as doc:
        texts = [page.get_text().strip() for page in doc]
    if not any(texts):
        return ""
    return "\n\n".join(f"--- Page {i} ---\n{text}" for i, text in enumerate(texts, 1))


def extract_images(data: bytes) -> list[tuple[str, bytes]]:
    """Every embedded picture once, in its original format."""
    found: dict[int, tuple[str, bytes]] = {}
    with pdf.open_doc(data) as doc:
        for number, page in enumerate(doc, 1):
            for xref in (image[0] for image in page.get_images(full=True)):
                if xref not in found and (image := doc.extract_image(xref)):
                    name = f"page_{number:03d}_image_{len(found) + 1:03d}.{image['ext']}"
                    found[xref] = (name, image["image"])
    return list(found.values())


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with ui.workspace([file]):
        mode = st.radio("What to extract", ["Text", "Images"], horizontal=True)

        def job() -> ui.Result:
            if mode == "Text":
                text = extract_text(file.data)
                if not text:
                    raise UserError("No text found. If this is a scan, use OCR PDF first.")
                return ui.Result(text.encode(), output_name(file.name, "text", "txt"), "text/plain",
                                 "Your text file is ready.")
            images = extract_images(file.data)
            if not images:
                raise UserError("This PDF has no embedded images. Use PDF to JPG / PNG to save whole pages.")
            return ui.Result(zip_files(images), output_name(file.name, "images", "zip"),
                             "application/zip", f"Found {len(images)} image(s).")

        ui.process("Extract", job)
