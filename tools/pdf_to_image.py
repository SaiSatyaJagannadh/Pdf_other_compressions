"""PDF to JPG / PNG."""
from __future__ import annotations

from collections.abc import Iterator

import streamlit as st

import ui
from utils import pdf
from utils.files import output_name, zip_files


def pages_to_images(data: bytes, fmt: str, dpi: int) -> Iterator[bytes]:
    """Yield one encoded image per page. `fmt` is jpg or png."""
    with pdf.open_doc(data) as doc:
        for page in doc:
            pix = pdf.render(page, dpi)
            yield pix.tobytes("jpeg", jpg_quality=90) if fmt == "jpg" else pix.tobytes("png")


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with ui.workspace([file]):
        fmt = st.radio("Format", ["JPG", "PNG"], horizontal=True).lower()
        dpi = st.select_slider("Resolution (DPI)", [72, 100, 150, 200, 300, 600], value=150)

        def job() -> ui.Result:
            with pdf.open_doc(file.data) as doc:
                count, preview = doc.page_count, pdf.thumbnail(doc)
            images = pages_to_images(file.data, fmt, dpi)
            if count == 1:
                mime = "image/jpeg" if fmt == "jpg" else "image/png"
                return ui.Result(next(images), output_name(file.name, "page_001", fmt), mime,
                                 "Your image is ready.", preview=preview)
            names = (output_name(file.name, f"page_{i:03d}", fmt) for i in range(1, count + 1))
            return ui.Result(zip_files(zip(names, images)), output_name(file.name, fmt, "zip"),
                             "application/zip", f"{count} images are ready.", preview=preview)

        ui.process("Convert to images", job)
