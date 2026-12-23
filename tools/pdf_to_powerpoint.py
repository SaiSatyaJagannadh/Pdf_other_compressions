"""PDF to PowerPoint: page artwork as background, text as editable boxes."""
from __future__ import annotations

import io

import pymupdf
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Pt

import ui
from utils import pdf
from utils.files import output_name

PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
DPI = 150


def _clean(text: str) -> str:
    return "".join(c for c in text if c >= " " or c == "\t")


def to_pptx(data: bytes) -> bytes:
    """One slide per page."""
    deck = Presentation()
    with pdf.open_doc(data) as doc:
        first = doc[0].rect
        fit = min(1.0, 4000 / max(first.width, first.height))  # PowerPoint allows 56 inches at most
        fit = max(fit, 72 / min(first.width, first.height))  # and one inch at least
        width, height = first.width * fit, first.height * fit
        deck.slide_width, deck.slide_height = Pt(width), Pt(height)
        for page in doc:
            page.remove_rotation()
            scale = min(width / page.rect.width, height / page.rect.height)
            lines = [line for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                     if abs(line["dir"][0] - 1) < 0.01 and any(s["text"].strip() for s in line["spans"])]
            for line in lines:
                page.add_redact_annot(pymupdf.Rect(line["bbox"]), fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            slide.shapes.add_picture(io.BytesIO(pdf.render(page, DPI).tobytes("png")), 0, 0,
                                     Pt(page.rect.width * scale), Pt(page.rect.height * scale))
            for line in lines:
                _add_line(slide, line, scale)
    buf = io.BytesIO()
    deck.save(buf)
    return buf.getvalue()


def _add_line(slide, line: dict, scale: float) -> None:
    x0, y0, x1, y1 = (v * scale for v in line["bbox"])
    box = slide.shapes.add_textbox(Pt(x0), Pt(y0), Pt((x1 - x0) * 1.05 + 4), Pt(y1 - y0)).text_frame
    box.margin_left = box.margin_right = box.margin_top = box.margin_bottom = 0
    box.word_wrap = False
    for span in line["spans"]:
        run = box.paragraphs[0].add_run()
        run.text = _clean(span["text"])
        font = run.font
        font.size = Pt(max(1, round(span["size"] * scale, 1)))
        font.name = span["font"].split("+")[-1].split("-")[0].split(",")[0]
        font.bold, font.italic = bool(span["flags"] & 16), bool(span["flags"] & 2)
        font.color.rgb = RGBColor(*pymupdf.sRGB_to_rgb(span["color"]))


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with ui.workspace([file]):
        ui.process("Convert to PowerPoint", lambda: ui.Result(
            to_pptx(file.data), output_name(file.name, "", "pptx"), PPTX, "Your slides are ready.",
            "Text is editable. Pictures and drawings are part of the slide background."))
