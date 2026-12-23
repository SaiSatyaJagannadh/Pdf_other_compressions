"""PDF to Word (.docx)."""
from __future__ import annotations

import io
import logging

import ui
from utils import pdf
from utils.files import output_name

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def to_docx(data: bytes) -> bytes:
    """Convert with pdf2docx, entirely in memory."""
    from pdf2docx import Converter  # heavy import, only when used

    logging.disable(logging.WARNING)  # pdf2docx logs its progress on the root logger
    buf = io.BytesIO()
    converter = Converter(stream=data)
    try:
        converter.convert(buf)
    finally:
        converter.close()
        logging.disable(logging.NOTSET)
    return buf.getvalue()


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with ui.workspace([file]):

        def job() -> ui.Result:
            with pdf.open_doc(file.data) as doc:
                has_text = any(page.get_text().strip() for page in doc)
                preview = pdf.thumbnail(doc)
            warning = "" if has_text else (
                "This PDF looks scanned, so the Word file contains pictures. Run OCR PDF first to get text.")
            return ui.Result(to_docx(file.data), output_name(file.name, "", "docx"), DOCX,
                             "Your Word file is ready.", warning, preview)

        ui.process("Convert to Word", job, "Converting. Complex layouts can take a few minutes...")
