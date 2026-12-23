"""Compare two PDFs side by side."""
from __future__ import annotations

from difflib import SequenceMatcher

import pymupdf
import streamlit as st

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name

GAP = 12
REMOVED, ADDED = (0.85, 0.18, 0.13), (0.12, 0.6, 0.3)

Word = tuple[int, pymupdf.Rect, str]  # page, position, text


def _words(doc: pymupdf.Document) -> list[Word]:
    words: list[Word] = []
    for page in doc:
        page.remove_rotation()
        words += [(page.number, pymupdf.Rect(w[:4]), w[4]) for w in page.get_text("words", sort=True)]
    return words


def compare(old: bytes, new: bytes) -> tuple[bytes, int, int]:
    """Return (side-by-side PDF, words removed, words added)."""
    with pdf.open_doc(old) as a, pdf.open_doc(new) as b, pymupdf.open() as out:
        left, right = _words(a), _words(b)
        if not left or not right:
            raise UserError("One of these files has no text to compare. If it is a scan, use OCR PDF first.")
        texts = [w[2] for w in left], [w[2] for w in right]
        # ponytail: autojunk keeps huge files fast but slightly less exact; fine for a visual diff.
        blocks = SequenceMatcher(None, *texts, autojunk=len(left) + len(right) > 20_000).get_opcodes()
        removed = [w for op, i, j, _, _ in blocks if op in ("delete", "replace") for w in left[i:j]]
        added = [w for op, _, _, i, j in blocks if op in ("insert", "replace") for w in right[i:j]]
        for number in range(max(a.page_count, b.page_count)):
            rects = [d[number].rect if number < d.page_count else pymupdf.Rect() for d in (a, b)]
            page = out.new_page(width=rects[0].width + rects[1].width + GAP or 100,
                                height=max(r.height for r in rects) or 100)
            offset = 0.0
            for doc, rect, marks, color in ((a, rects[0], removed, REMOVED), (b, rects[1], added, ADDED)):
                if number < doc.page_count:
                    page.show_pdf_page(pymupdf.Rect(offset, 0, offset + rect.width, rect.height), doc, number)
                    for _, spot, _ in (m for m in marks if m[0] == number):
                        page.draw_rect(spot + (offset, 0, offset, 0), color=None, fill=color, fill_opacity=0.35)
                offset = rects[0].width + GAP
        return pdf.save_doc(out), len(removed), len(added)


def render() -> None:
    """Tool page."""
    a, b = st.columns(2)
    with a:
        old = ui.upload(["pdf"], label="Original version", name="old")
    with b:
        new = ui.upload(["pdf"], label="Changed version", name="new")
    if not (old and new):
        return
    with ui.workspace([old[0], new[0]]):
        st.markdown("Removed words are marked **red** on the left, added words **green** on the right.")

        def job() -> ui.Result:
            data, removed, added = compare(old[0].data, new[0].data)
            message = f"{removed} word(s) removed, {added} added." if removed or added else "The text is identical."
            return ui.pdf_result(data, output_name(new[0].name, "comparison"), message,
                                 "Only text is compared, not pictures or formatting.")

        ui.process("Compare PDFs", job)
