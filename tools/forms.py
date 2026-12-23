"""Fill in PDF forms."""
from __future__ import annotations

import pymupdf
import streamlit as st

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name
from utils.state import k

MAX_FIELDS = 300
CHECK, RADIO = pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON
CHOICES = (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, pymupdf.PDF_WIDGET_TYPE_LISTBOX)
TEXT = pymupdf.PDF_WIDGET_TYPE_TEXT


def read_fields(data: bytes) -> dict[str, dict]:
    """Fillable fields by name: type, label, current value and options."""
    fields: dict[str, dict] = {}
    with pdf.open_doc(data) as doc:
        for page in doc:
            for w in page.widgets() or []:
                if w.field_type not in (TEXT, CHECK, RADIO, *CHOICES) or (w.field_flags or 0) & 1:
                    continue  # buttons, signatures and read-only fields
                info = fields.setdefault(w.field_name, {
                    "type": w.field_type, "label": w.field_label or w.field_name, "page": page.number + 1,
                    "value": w.field_value, "options": []})
                if w.field_type == RADIO:
                    info["options"].append(w.on_state())
                    if w.field_value not in ("Off", False, None, ""):
                        info["value"] = w.field_value
                elif w.field_type in CHOICES:
                    info["options"] = [c[1] if isinstance(c, (list, tuple)) else c for c in w.choice_values or []]
    return fields


def fill(data: bytes, values: dict[str, str | bool], flatten: bool) -> bytes:
    """Write the values; `flatten` turns fields into ordinary page content."""
    with pdf.open_doc(data) as doc:
        for page in doc:
            for w in page.widgets() or []:
                if w.field_name not in values:
                    continue
                value = values[w.field_name]
                if w.field_type == RADIO:
                    if w.on_state() != value:
                        continue
                    value = True
                w.field_value = value
                w.update()
        if flatten:
            doc.bake(annots=False, widgets=True)
        return pdf.save_doc(doc)


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    fields = read_fields(file.data)
    if not fields:
        raise UserError("This PDF has no fillable fields. Use Edit PDF to write on it instead.")
    with ui.workspace([file]):
        values: dict[str, str | bool] = {}
        for number, (name, f) in enumerate(list(fields.items())[:MAX_FIELDS]):
            label, key = f"{f['label']} (page {f['page']})", k(f"field_{file.id}_{number}")
            if f["type"] == CHECK:
                values[name] = st.checkbox(label, value=f["value"] not in ("Off", False, None, ""), key=key)
            elif f["options"]:
                index = f["options"].index(f["value"]) if f["value"] in f["options"] else None
                choice = st.selectbox(label, f["options"], index=index, key=key)
                if choice is not None:
                    values[name] = choice
            else:
                values[name] = st.text_input(label, str(f["value"] or ""), key=key)
        if len(fields) > MAX_FIELDS:
            st.warning(f"Only the first {MAX_FIELDS} fields are shown.")
        flatten = st.checkbox("Lock the answers so they can no longer be edited")
        ui.process("Fill form", lambda: ui.pdf_result(
            fill(file.data, values, flatten), output_name(file.name, "filled")))
