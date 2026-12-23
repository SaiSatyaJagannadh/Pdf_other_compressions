"""JPG / PNG to PDF."""
from __future__ import annotations

import io

import pymupdf
import streamlit as st
from PIL import Image, ImageOps

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name

A4, LETTER = (595.28, 841.89), (612.0, 792.0)
SIZES = {"A4": A4, "Letter": LETTER, "Fit to image": None}
MARGINS = {"None": 0, "Small": 20, "Large": 50}
FIT_DPI = 96


def _open(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG"))
        image.load()
        return image
    except Exception:
        raise UserError("One of the images is damaged or too large to open.") from None


def normalize(data: bytes) -> tuple[bytes, int, int]:
    """Upright, opaque image bytes plus size. Ordinary JPEGs pass through untouched."""
    image = _open(data)
    if image.format == "JPEG" and image.mode in ("RGB", "L") and image.getexif().get(0x0112, 1) == 1:
        return data, image.width, image.height
    keep_png = image.format == "PNG"
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    elif image.mode != "L":
        image = image.convert("RGB")
    buf = io.BytesIO()
    image.save(buf, "PNG") if keep_png else image.save(buf, "JPEG", quality=92)
    return buf.getvalue(), image.width, image.height


def images_to_pdf(images: list[bytes], size: tuple[float, float] | None, margin: float) -> bytes:
    """One page per image. `size` None makes each page as big as its image."""
    with pymupdf.open() as doc:
        for raw in images:
            data, width, height = normalize(raw)
            if size is None:
                page_w = width * 72 / FIT_DPI + 2 * margin
                page_h = height * 72 / FIT_DPI + 2 * margin
            else:  # turn the paper to match the picture
                page_w, page_h = sorted(size, reverse=width > height)
            page = doc.new_page(width=page_w, height=page_h)
            page.insert_image(page.rect + (margin, margin, -margin, -margin), stream=data)
        return pdf.save_doc(doc)


def _thumb(data: bytes) -> bytes:
    image = ImageOps.exif_transpose(_open(data)).convert("RGB")
    image.thumbnail((88, 88))
    buf = io.BytesIO()
    image.save(buf, "JPEG")
    return buf.getvalue()


def render() -> None:
    """Tool page."""
    files = ui.upload(["jpg", "jpeg", "png"], multiple=True)
    if not files:
        return
    left, right = ui.split_view()
    with left:
        ordered = ui.order_files(files, _thumb)
    with right:
        size = st.selectbox("Page size", list(SIZES))
        margin = st.selectbox("Margin", list(MARGINS))
        ui.process("Convert to PDF", lambda: ui.pdf_result(
            images_to_pdf([f.data for f in ordered], SIZES[size], MARGINS[margin]),
            output_name(ordered[0].name, "images" if len(ordered) > 1 else "")))
