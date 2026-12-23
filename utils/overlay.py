"""Draw text, images and shapes onto pages. Positions are fractions of the visible page."""
from __future__ import annotations

from dataclasses import dataclass
from html import escape

import pymupdf


@dataclass(frozen=True)
class Item:
    """One thing added to one page."""

    page: int
    kind: str  # text, image, highlight, box, cover
    box: tuple[float, float, float, float]
    text: str = ""
    size: float = 14
    color: str = "#000000"
    style: str = ""  # extra CSS for text
    image: bytes = b""


def visual_rect(page: pymupdf.Page, box: tuple[float, ...] | list[float]) -> pymupdf.Rect:
    """Fractions -> points on the page as the reader sees it."""
    width, height = page.rect.width, page.rect.height
    return pymupdf.Rect(box[0] * width, box[1] * height, box[2] * width, box[3] * height)


def page_rect(page: pymupdf.Page, box: tuple[float, ...] | list[float]) -> pymupdf.Rect:
    """Fractions -> the page's own unrotated coordinates."""
    return (visual_rect(page, box) * page.derotation_matrix).normalize()


def rgb(color: str) -> tuple[float, float, float]:
    """'#ff0000' -> (1, 0, 0)."""
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def draw(page: pymupdf.Page, item: Item) -> None:
    """Apply one item to its page."""
    if not page.is_wrapped:
        page.wrap_contents()
    rect = page_rect(page, item.box)
    if item.kind == "text":
        html = escape(item.text).replace("\n", "<br>")
        css = f"* {{font-family: sans-serif; font-size: {item.size}px; color: {item.color}; {item.style}}}"
        page.insert_htmlbox(rect, f"<div>{html}</div>", css=css, rotate=page.rotation)
    elif item.kind == "image":
        page.insert_image(rect, stream=item.image, rotate=page.rotation)
    elif item.kind == "highlight":
        page.draw_rect(rect, color=None, fill=rgb(item.color), fill_opacity=0.35)
    elif item.kind == "box":
        page.draw_rect(rect, color=rgb(item.color), width=2)
    elif item.kind == "cover":
        page.draw_rect(rect, color=None, fill=rgb(item.color))


def apply(doc: pymupdf.Document, items: list[Item], only_page: int | None = None) -> None:
    """Apply items in order; `only_page` limits the work for previews."""
    for item in items:
        if only_page is None or item.page == only_page:
            draw(doc[item.page], item)
