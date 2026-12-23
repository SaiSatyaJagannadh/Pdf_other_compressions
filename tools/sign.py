"""Sign PDF with a drawn, typed or uploaded signature."""
from __future__ import annotations

import streamlit as st

import canvas
import ui
from tools.edit import edit, preview
from utils.errors import UserError
from utils.files import output_name
from utils.images import to_png
from utils.overlay import Item
from utils.state import k

DEFAULT_BOX = [0.58, 0.82, 0.92, 0.90]


def signature_items(pages: list[int], box: list[float], png: bytes = b"", name: str = "") -> list[Item]:
    """The same signature on each page: a picture, or a typed name in italics."""
    if png:
        return [Item(p, "image", tuple(box), image=png) for p in pages]
    return [Item(p, "text", tuple(box), name, 30, "#14213D", "font-family: serif; font-style: italic;")
            for p in pages]


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    left, right = ui.split_view()
    with left:
        page, count = ui.page_picker(file)
        st.caption("Drag on the page to choose where the signature goes.")
        boxes = canvas.page_boxes(preview(file.data, [], page), k(f"sign_{page}"), [DEFAULT_BOX])
    with right:
        mode = st.radio("Signature", ["Draw", "Type", "Upload"], horizontal=True)
        png, name = b"", ""
        if mode == "Draw":
            png = canvas.signature_pad(k("signature")) or b""
        elif mode == "Type":
            name = st.text_input("Your name", key=k("signer"), max_chars=80).strip()
        else:
            photo = st.file_uploader("Photo or scan of your signature", ["png", "jpg", "jpeg"],
                                     key=k("signature_file"), max_upload_size=20)
            png = photo.getvalue() if photo else b""
        everywhere = count > 1 and st.checkbox("Sign every page")
        st.caption("This adds the look of a signature. It is not a certificate-based digital signature.")

        def job() -> ui.Result:
            if not (png or name):
                raise UserError("Add your signature first.")
            clean = to_png(png, clear_paper=True) if png else b""
            pages = list(range(count)) if everywhere else [page]
            items = signature_items(pages, (boxes or [DEFAULT_BOX])[0], clean, name)
            return ui.pdf_result(edit(file.data, items), output_name(file.name, "signed"), "Your PDF is signed.")

        ui.process("Sign PDF", job)
