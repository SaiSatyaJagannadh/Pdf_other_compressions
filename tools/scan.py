"""Scan to PDF with the camera."""
from __future__ import annotations

import io

import streamlit as st
from PIL import Image, ImageOps

import ui
from tools.image_to_pdf import A4, images_to_pdf
from utils.state import k

MAX_PAGES = 50


def clean(photo: bytes) -> bytes:
    """Grayscale with stretched contrast, so a photo looks like a scan."""
    image = ImageOps.autocontrast(ImageOps.exif_transpose(Image.open(io.BytesIO(photo))).convert("L"), cutoff=(2, 40))
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _remove(index: int) -> None:
    del st.session_state["work_shots"][index]
    st.session_state.pop("work_result", None)


def render() -> None:
    """Tool page."""
    shots: list[bytes] = st.session_state.setdefault("work_shots", [])
    left, right = ui.split_view()
    with left:
        # A new key after every page brings the live camera back.
        photo = st.camera_input("Take a photo of the page", key=k(f"camera_{st.session_state.get('work_taken', 0)}"))
        if photo and len(shots) < MAX_PAGES and st.button("Add this page", icon=":material/add:", key="add_shot"):
            shots.append(photo.getvalue())
            st.session_state["work_taken"] = st.session_state.get("work_taken", 0) + 1
            st.session_state.pop("work_result", None)
            st.rerun()
        with st.container(key="previews"):
            for index, shot in enumerate(shots):
                with st.container(key=f"thumb_view_{index}"):
                    st.image(shot, width="stretch", alt=f"Page {index + 1}")
                    st.button("Remove", key=f"remove_{index}", icon=":material/delete:",
                              on_click=_remove, args=(index,))
    with right:
        st.markdown(f"**{len(shots)} page(s) ready.** Your browser will ask for permission to use the camera.")
        document = st.checkbox("Clean up: black and white, more contrast", value=True)
        if shots:
            ui.process("Save as PDF", lambda: ui.pdf_result(
                images_to_pdf([clean(s) if document else s for s in shots], A4, 0), "scan.pdf"))
