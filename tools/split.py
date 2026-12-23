"""Split PDF."""
from __future__ import annotations

import streamlit as st

import ui
from utils import pdf
from utils.files import output_name, zip_files
from utils.ranges import every_n, parse_groups

MODES = ["Page ranges", "Every N pages", "Extract all pages"]


def split(data: bytes, groups: list[list[int]]) -> list[bytes]:
    """One PDF per group of zero-based pages."""
    with pdf.open_pike(data) as src:
        return [pdf.build(src, ((p, 0) for p in group)) for group in groups]


def _label(group: list[int]) -> str:
    first, last = group[0] + 1, group[-1] + 1
    return f"page_{first}" if first == last else f"pages_{first}-{last}"


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    with ui.workspace([file]):
        with pdf.open_doc(file.data) as doc:
            count = doc.page_count
        mode = st.radio("How to split", MODES, horizontal=True)
        text, n = "", 1
        if mode == MODES[0]:
            text = st.text_input("Page ranges", placeholder="1-3,5,7-9",
                                 help="Each part between commas becomes its own file.")
        elif mode == MODES[1]:
            n = st.number_input("Pages per file", min_value=1, max_value=count, value=1)

        def job() -> ui.Result:
            groups = parse_groups(text, count) if mode == MODES[0] else every_n(count, int(n))
            parts = split(file.data, groups)
            if len(parts) == 1:
                return ui.pdf_result(parts[0], output_name(file.name, _label(groups[0])))
            names = (f"{i:03d}_{output_name(file.name, _label(g))}" for i, g in enumerate(groups, 1))
            return ui.Result(zip_files(zip(names, parts)), output_name(file.name, "split", "zip"),
                             "application/zip", f"Split into {len(parts)} files.")

        ui.process("Split PDF", job)
