"""Place text or an image on a page, correct on rotated and cropped pages too."""
from __future__ import annotations

import pymupdf

FONT = "hebo"  # Helvetica Bold, built into every PDF reader
MARGIN = 28  # points


def anchor(rect: pymupdf.Rect, position: str, width: float, height: float) -> pymupdf.Point:
    """Centre point for a width x height box at e.g. 'Bottom right' or 'Center'."""
    pos = position.lower()
    x, y = rect.width / 2, rect.height / 2
    if "left" in pos:
        x = MARGIN + width / 2
    elif "right" in pos:
        x = rect.width - MARGIN - width / 2
    if "top" in pos:
        y = MARGIN + height / 2
    elif "bottom" in pos:
        y = rect.height - MARGIN - height / 2
    return pymupdf.Point(x, y)


def rotated_box(width: float, height: float, angle: float) -> tuple[float, float]:
    """Bounding box of a box turned by `angle` degrees."""
    box = pymupdf.Rect(0, 0, width, height).quad.transform(pymupdf.Matrix(angle)).rect
    return box.width, box.height


def stamp_text(
    page: pymupdf.Page, text: str, position: str, size: float, *,
    angle: float = 0, opacity: float = 1, color: tuple[float, float, float] = (0, 0, 0),
) -> None:
    """Write text at a visual position, turned `angle` degrees counter-clockwise."""
    if not page.is_wrapped:
        page.wrap_contents()
    width = pymupdf.get_text_length(text, FONT, size)
    center = anchor(page.rect, position, *rotated_box(width, size, angle))
    center *= page.derotation_matrix
    start = center + pymupdf.Point(-width / 2, size * 0.35)
    page.insert_text(
        start, text, fontsize=size, fontname=FONT, color=color,
        fill_opacity=opacity, stroke_opacity=opacity,
        morph=(center, pymupdf.Matrix(angle + page.rotation)),
    )


def stamp_image(
    page: pymupdf.Page, png: bytes, aspect: float, position: str, width: float, xref: int = 0
) -> int:
    """Place an image; returns its xref so further pages can share the same copy."""
    if not page.is_wrapped:
        page.wrap_contents()
    height = width / aspect
    center = anchor(page.rect, position, width, height)
    half = pymupdf.Point(width / 2, height / 2)
    box = pymupdf.Rect(center - half, center + half) * page.derotation_matrix
    source = {"xref": xref} if xref else {"stream": png}
    return page.insert_image(box, rotate=page.rotation, **source)
