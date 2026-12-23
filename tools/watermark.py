"""Add a text or image watermark."""
from __future__ import annotations

import io

import streamlit as st
from PIL import Image, ImageOps

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import looks_like
from utils.stamp import stamp_image, stamp_text
from utils.state import clear_work, k

POSITIONS = ["Center", "Top left", "Top center", "Top right", "Bottom left", "Bottom center", "Bottom right"]
MAX_SIDE = 1600


def text_watermark(
    data: bytes, text: str, position: str, size: float, angle: float, opacity: float, color: str
) -> bytes:
    """Stamp text on every page. `color` is #rrggbb."""
    if not text.strip():
        raise UserError("Enter the watermark text.")
    try:
        text.encode("latin-1")
    except UnicodeEncodeError:
        raise UserError(
            "Text watermarks support Latin letters only. For other scripts or emoji, use an image."
        ) from None
    rgb = tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    with pdf.open_doc(data) as doc:
        for page in doc:
            stamp_text(page, text.strip(), position, size, angle=angle, opacity=opacity, color=rgb)
        return pdf.save_doc(doc)


def image_watermark(
    data: bytes, picture: bytes, position: str, scale: float, angle: float, opacity: float
) -> bytes:
    """Stamp a picture on every page. `scale` is a fraction of the page width."""
    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(picture), formats=("JPEG", "PNG")))
        image = image.convert("RGBA")
    except Exception:
        raise UserError("The watermark image is damaged.") from None
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    if angle:
        image = image.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    image.putalpha(image.getchannel("A").point(lambda a: round(a * opacity)))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    with pdf.open_doc(data) as doc:
        xref = 0
        for page in doc:
            xref = stamp_image(page, buf.getvalue(), image.width / image.height, position,
                               page.rect.width * scale, xref)
        return pdf.save_doc(doc)


def render() -> None:
    """Tool page."""
    files = ui.upload_pdfs()
    if not files:
        return
    with ui.workspace(files):
        kind = st.radio("Watermark", ["Text", "Image"], horizontal=True)
        text, picture, size, color, scale = "", None, 60, "#D92D20", 40
        if kind == "Text":
            text = st.text_input("Text", value="CONFIDENTIAL", key=k("watermark_text"), max_chars=100)
            a, b = st.columns(2)
            size = a.number_input("Font size", 8, 200, 60)
            color = b.color_picker("Color", color)
        else:
            picture = st.file_uploader("Watermark image", ["png", "jpg", "jpeg"], key=k("watermark_image"),
                                       max_upload_size=20, on_change=clear_work)
            scale = st.slider("Width (% of page)", 5, 100, scale)
        position = st.selectbox("Position", POSITIONS)
        a, b = st.columns(2)
        opacity = a.slider("Opacity (%)", 5, 100, 30) / 100
        angle = b.slider("Rotation (degrees)", -180, 180, 45 if kind == "Text" else 0,
                         key=f"angle_{kind}")

        def stamp(data: bytes) -> bytes:
            if kind == "Text":
                return text_watermark(data, text, position, size, angle, opacity, color)
            if picture is None:
                raise UserError("Add a watermark image first.")
            raw = picture.getvalue()
            if not (looks_like(raw, "png") or looks_like(raw, "jpg")):
                raise UserError("The watermark is not a valid JPG or PNG image.")
            return image_watermark(data, raw, position, scale / 100, angle, opacity)

        ui.process("Add watermark", lambda: ui.batch(files, stamp, "watermarked"))
