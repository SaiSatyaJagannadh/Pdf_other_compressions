"""Protect PDF with a password."""
from __future__ import annotations

import pikepdf
import streamlit as st

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name
from utils.state import k


def protect(data: bytes, password: str) -> bytes:
    """Encrypt with AES-256."""
    with pdf.open_pike(data) as doc:
        return pdf.save_pike(doc, encryption=pikepdf.Encryption(user=password, owner=password, R=6))


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    password = st.text_input("Password", type="password", key=k("password"), autocomplete="new-password")
    repeat = st.text_input("Repeat password", type="password", key=k("password2"),
                           autocomplete="new-password")

    def job() -> ui.Result:
        if not password:
            raise UserError("Enter a password.")
        if password != repeat:
            raise UserError("The passwords do not match.")
        if len(password.encode()) > 127:
            raise UserError("PDF passwords can be at most 127 bytes long.")
        return ui.Result(protect(file.data, password), output_name(file.name, "protected"),
                         message="Your PDF is encrypted. Keep the password safe: it cannot be recovered.")

    ui.process("Protect PDF", job)
