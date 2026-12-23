"""Shared PDF helpers built on PyMuPDF and pikepdf."""
from __future__ import annotations

import io
import math
from collections.abc import Iterable

import pikepdf
import pymupdf

from utils.errors import BAD_PDF, ENCRYPTED, UserError

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

# Keeps one rendered page under ~120 MB of RAM, whatever its paper size.
MAX_PIXELS = 40_000_000


def open_doc(data: bytes) -> pymupdf.Document:
    """Open with PyMuPDF, translating failures into friendly errors."""
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise UserError(BAD_PDF) from None
    if doc.needs_pass:
        raise UserError(ENCRYPTED)
    if doc.page_count == 0:
        raise UserError(BAD_PDF)
    return doc


def open_pike(data: bytes) -> pikepdf.Pdf:
    """Open with pikepdf, translating failures into friendly errors."""
    try:
        return pikepdf.open(io.BytesIO(data))
    except pikepdf.PasswordError:
        raise UserError(ENCRYPTED) from None
    except pikepdf.PdfError:
        raise UserError(BAD_PDF) from None


def save_pike(pdf: pikepdf.Pdf, **kwargs: object) -> bytes:
    """Save a pikepdf document to bytes, losslessly packed."""
    buf = io.BytesIO()
    pdf.save(
        buf,
        object_stream_mode=pikepdf.ObjectStreamMode.generate,
        compress_streams=True,
        **kwargs,
    )
    return buf.getvalue()


def save_doc(doc: pymupdf.Document) -> bytes:
    """Save a PyMuPDF document to bytes without unused objects."""
    return doc.tobytes(garbage=3, deflate=True)


def render(page: pymupdf.Page, dpi: int, gray: bool = False) -> pymupdf.Pixmap:
    """Render a page, lowering the DPI only if the bitmap would exhaust memory."""
    zoom = dpi / 72
    pixels = page.rect.width * page.rect.height * zoom**2
    if pixels > MAX_PIXELS:
        zoom *= math.sqrt(MAX_PIXELS / pixels)
    colorspace = pymupdf.csGRAY if gray else pymupdf.csRGB
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=colorspace, alpha=False)


def thumbnail(doc: pymupdf.Document, index: int = 0, width: int = 260) -> bytes:
    """Small JPEG of one page."""
    page = doc[index]
    dpi = max(1, round(72 * width / max(page.rect.width, 1)))
    return render(page, dpi).tobytes("jpeg")


def build(src: pikepdf.Pdf, pages: Iterable[tuple[int, int]]) -> bytes:
    """New PDF from (zero-based page, extra clockwise rotation) pairs."""
    out = pikepdf.Pdf.new()
    for index, angle in pages:
        out.pages.append(src.pages[index])
        if angle % 360:
            out.pages[-1].rotate(angle % 360, relative=True)
    return save_pike(out)


def find_tables(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, list[list[str]]]]:
    """Tables as (position, rows), without the empty rows and columns that double borders produce."""
    found = []
    for table in page.find_tables().tables:
        rows = [[(cell or "").strip() for cell in row] for row in table.extract()]
        rows = [row for row in rows if any(row)]
        keep = [i for i in range(max(map(len, rows), default=0)) if any(i < len(r) and r[i] for r in rows)]
        if keep:
            found.append((pymupdf.Rect(table.bbox), [[r[i] if i < len(r) else "" for i in keep] for r in rows]))
    return found
