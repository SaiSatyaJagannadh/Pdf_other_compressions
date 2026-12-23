"""Create a workflow: several tools in one go."""
from __future__ import annotations

from collections.abc import Callable

import streamlit as st

import ui
from tools.compress import PRESETS, compress_preset
from tools.metadata import write_metadata
from tools.ocr import ocr
from tools.page_numbers import POSITIONS, add_numbers
from tools.protect import protect
from tools.repair import repair
from tools.rotate import rotate
from tools.watermark import text_watermark
from utils.errors import UserError
from utils.state import k
from utils.system import missing

Step = Callable[[bytes], bytes]
STEPS = {"Repair": (), "OCR": ("tesseract", "gs"), "Rotate": (), "Page numbers": (), "Watermark": (),
         "Remove metadata": (), "Compress": ("gs",), "Protect": ()}


def run_steps(data: bytes, steps: list[Step]) -> bytes:
    """Feed the output of each step into the next one."""
    for step in steps:
        data = step(data)
    return data


def _options(name: str) -> Step:
    """Show the options of one step and return the function that performs it."""
    if name == "Rotate":
        angle = st.selectbox("Rotate clockwise by", [90, 180, 270], format_func=lambda a: f"{a}°")
        return lambda data: rotate(data, angle)
    if name == "Page numbers":
        position = st.selectbox("Page number position", POSITIONS)
        return lambda data: add_numbers(data, position, 12, 1)
    if name == "Watermark":
        text = st.text_input("Watermark text", "CONFIDENTIAL", key=k("flow_mark"), max_chars=100)
        return lambda data: text_watermark(data, text, "Center", 60, 45, 0.3, "#D92D20")
    if name == "Compress":
        preset = st.selectbox("Compression", list(PRESETS), index=1)
        return lambda data: compress_preset(data, preset, False)
    if name == "Protect":
        password = st.text_input("Password for the result", type="password", key=k("flow_password"),
                                 autocomplete="new-password")

        def lock(data: bytes) -> bytes:
            if not password:
                raise UserError("Enter a password for the Protect step.")
            return protect(data, password)
        return lock
    return {"Repair": lambda data: repair(data)[0], "OCR": ocr,
            "Remove metadata": lambda data: write_metadata(data, None)}[name]


def render() -> None:
    """Tool page."""
    files = ui.upload_pdfs()
    if not files:
        return
    with ui.workspace(files):
        available = [name for name, needs in STEPS.items() if not missing(needs)]
        chosen = st.multiselect("Steps, in the order you pick them", available, placeholder="Add a step")
        if "Protect" in chosen and chosen[-1] != "Protect":
            chosen = [c for c in chosen if c != "Protect"] + ["Protect"]
            st.caption("Protect always runs last, because no tool can change a locked file.")
        steps = [_options(name) for name in chosen]

        def job() -> ui.Result:
            if not steps:
                raise UserError("Add at least one step.")
            return ui.batch(files, lambda data: run_steps(data, steps), "workflow",
                            f"Done: {', '.join(chosen)}.", preview="Protect" not in chosen)

        ui.process("Run workflow", job, "Running your workflow...")
