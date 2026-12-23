"""PDF to PDF/A."""
from __future__ import annotations

import sys

import streamlit as st

import ui
from utils.errors import ENCRYPTED, UserError
from utils.system import run
from utils.temp import temp_dir

TIMEOUT = 900
LEVELS = {"PDF/A-2b (recommended)": "pdfa-2", "PDF/A-1b (oldest)": "pdfa-1", "PDF/A-3b": "pdfa-3"}


def to_pdfa(data: bytes, level: str = "pdfa-2") -> bytes:
    """Convert with ocrmypdf and Ghostscript, without running OCR."""
    with temp_dir() as tmp:
        source, target = tmp / "in.pdf", tmp / "out.pdf"
        source.write_bytes(data)
        code, _ = run([
            sys.executable, "-m", "ocrmypdf", "--skip-text", "--tesseract-timeout", "0", "--output-type", level,
            "--optimize", "0", "--jobs", "1", "--quiet", str(source), str(target)], tmp, TIMEOUT)
        if code == 8:
            raise UserError(ENCRYPTED)
        if code != 0 or not target.exists():  # 10 means the file was written but is not valid PDF/A
            raise UserError("This PDF uses features that PDF/A does not allow, so it could not be converted.")
        return target.read_bytes()


def render() -> None:
    """Tool page."""
    files = ui.upload_pdfs()
    if not files:
        return
    with ui.workspace(files):
        level = LEVELS[st.selectbox("Conformance level", list(LEVELS))]
        ui.process("Convert to PDF/A", lambda: ui.batch(files, lambda data: to_pdfa(data, level), "pdfa"))
