"""Image clean-up shared by several tools."""
from __future__ import annotations

import io

from PIL import Image, ImageOps

from utils.errors import UserError


def to_png(data: bytes, max_side: int = 1600, clear_paper: bool = False) -> bytes:
    """Upright PNG. `clear_paper` turns white paper transparent and trims it (for signatures)."""
    try:
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(data), formats=("JPEG", "PNG"))).convert("RGBA")
    except Exception:
        raise UserError("This image is damaged or not a JPG or PNG.") from None
    image.thumbnail((max_side, max_side))
    if clear_paper:
        darkness = ImageOps.invert(image.convert("L")).point(lambda v: 0 if v < 60 else min(255, v * 2))
        if image.getchannel("A").getextrema()[0] == 255:  # a photo or scan: ink is what is dark
            image.putalpha(darkness)
        if box := image.getchannel("A").getbbox():
            image = image.crop(box)
        else:
            raise UserError("The signature is empty.")
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()
