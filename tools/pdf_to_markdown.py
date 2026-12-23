"""PDF to Markdown."""
from __future__ import annotations

import re
from collections import Counter

import pymupdf

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name

_BULLET = re.compile(r"^[•◦▪‣●○∙·–]\s*")


def _span(span: dict) -> str:
    text = span["text"]
    core = text.strip()
    if not core:
        return text
    mark = "**" * bool(span["flags"] & 16) + "*" * bool(span["flags"] & 2)
    return text.replace(core, f"{mark}{core}{mark[::-1]}") if mark else text


def to_markdown(data: bytes) -> str:
    """Headings by font size, bullets, bold/italic, and tables."""
    with pdf.open_doc(data) as doc:
        pages = [page.get_text("dict", sort=True)["blocks"] for page in doc]
        sizes = Counter()
        for block in (b for blocks in pages for b in blocks):
            for span in (s for line in block.get("lines", []) for s in line["spans"]):
                sizes[round(span["size"])] += len(span["text"].strip())
        if not +sizes:
            raise UserError("No text found. If this is a scan, use OCR PDF first.")
        body = sizes.most_common(1)[0][0]
        levels = {size: min(i, 4) for i, size in enumerate(sorted((s for s in sizes if s > body * 1.1), reverse=True), 1)}
        parts: list[str] = []
        for page, blocks in zip(doc, pages):
            tables = [(box, _table(rows)) for box, rows in pdf.find_tables(page)]
            for block in blocks:
                box = pymupdf.Rect(block["bbox"])
                middle = (box.tl + box.br) / 2
                inside = next((t for t in tables if middle in t[0]), None)
                if inside:
                    if inside[1] not in parts:
                        parts.append(inside[1])
                elif block.get("lines"):
                    parts += _block(block["lines"], levels)
    return "\n\n".join(p for p in parts if p.strip()) + "\n"


def _table(rows: list[list[str]]) -> str:
    """Rows as a Markdown table; the first row is the header."""
    lines = ["| " + " | ".join(c.replace("|", "\\|").replace("\n", " ") for c in row) + " |" for row in rows]
    lines.insert(1, "|" + " --- |" * len(rows[0]))
    return "\n".join(lines)


def _block(lines: list[dict], levels: dict[int, int]) -> list[str]:
    """Paragraphs, headings and bullets of one text block."""
    parts: list[str] = []
    joinable = False
    for line in lines:
        plain = "".join(s["text"] for s in line["spans"]).strip()
        if not plain:
            continue
        level = levels.get(round(max(s["size"] for s in line["spans"])))
        if level:
            parts.append(f"{'#' * level} {plain}")
        elif _BULLET.match(plain):
            parts.append("- " + _BULLET.sub("", "".join(map(_span, line["spans"])).strip()))
        elif joinable:
            parts[-1] += " " + "".join(map(_span, line["spans"])).strip()
        else:
            parts.append("".join(map(_span, line["spans"])).strip())
        joinable = not level
    return parts


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with ui.workspace([file]):
        ui.process("Convert to Markdown", lambda: ui.Result(
            to_markdown(file.data).encode(), output_name(file.name, "", "md"), "text/markdown",
            "Your Markdown file is ready."))
