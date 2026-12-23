"""Remove a password the user knows."""
from __future__ import annotations

import io

import pikepdf
import streamlit as st

import ui
from utils import pdf
from utils.errors import BAD_PDF, UserError
from utils.files import output_name
from utils.state import k


def unlock(data: bytes, password: str) -> bytes:
    """Return a copy without encryption."""
    try:
        with pikepdf.open(io.BytesIO(data), password=password) as doc:
            if not doc.is_encrypted:
                raise UserError("This PDF has no password. There is nothing to unlock.")
            return pdf.save_pike(doc, encryption=False)
    except pikepdf.PasswordError:
        raise UserError("Wrong password." if password else "Enter the password of this PDF.") from None
    except pikepdf.PdfError:
        raise UserError(BAD_PDF) from None


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf(allow_locked=True)
    if file is None:
        return
    with ui.workspace([file]):
        password = st.text_input("Password of this PDF", type="password", key=k("password"),
                                 autocomplete="off")
        ui.process("Unlock PDF", lambda: ui.pdf_result(
            unlock(file.data, password), output_name(file.name, "unlocked"), "The password was removed."))
