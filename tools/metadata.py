"""Edit or remove metadata."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.files import output_name
from utils.state import k

FIELDS = ("title", "author", "subject", "keywords")


def write_metadata(data: bytes, values: dict[str, str] | None) -> bytes:
    """Set the given fields, or remove all metadata when `values` is None."""
    with pdf.open_doc(data) as doc:
        doc.set_metadata({} if values is None else {**doc.metadata, **values})
        doc.del_xml_metadata()  # the XMP copy would contradict the new values
        return pdf.save_doc(doc)


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with ui.workspace([file]):
        with pdf.open_doc(file.data) as doc:
            current = doc.metadata
        mode = st.radio("Action", ["Edit", "Remove all metadata"], horizontal=True)
        values = None
        if mode == "Edit":
            values = {
                f: st.text_input(f.capitalize(), current.get(f) or "", key=k(f"{f}_{file.id}")) for f in FIELDS
            }
        ui.process("Save metadata" if values is not None else "Remove metadata", lambda: ui.pdf_result(
            write_metadata(file.data, values), output_name(file.name, "metadata" if values is not None else "clean")))
