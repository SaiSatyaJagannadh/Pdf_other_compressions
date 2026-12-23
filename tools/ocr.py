"""OCR: scanned PDF to searchable PDF."""
from __future__ import annotations

import sys

import streamlit as st

import ui
from utils.errors import BAD_PDF, ENCRYPTED, UserError
from utils.files import output_name
from utils.system import find, run
from utils.temp import temp_dir

TIMEOUT = 1500
MODES = {"Only pages without text": "--skip-text", "All pages (replaces existing text)": "--force-ocr"}
_ERRORS = {2: BAD_PDF, 8: ENCRYPTED}  # ocrmypdf exit codes


@st.cache_data
def languages() -> list[str]:
    """Installed Tesseract languages, English first."""
    with temp_dir() as tmp:
        _, out = run([find("tesseract") or "tesseract", "--list-langs"], tmp, 30)
    found = [line.strip() for line in out.splitlines()[1:] if line.strip() not in ("", "osd")]
    return sorted(found, key=lambda lang: lang != "eng") or ["eng"]


def ocr(data: bytes, language: str = "eng", mode: str = "--skip-text", deskew: bool = False) -> bytes:
    """Add an invisible text layer with ocrmypdf."""
    with temp_dir() as tmp:
        source, target = tmp / "in.pdf", tmp / "out.pdf"
        source.write_bytes(data)
        cmd = [sys.executable, "-m", "ocrmypdf", mode, "-l", language, "--output-type", "pdf",
               "--optimize", "0", "--jobs", "1", "--quiet"]
        if deskew:
            cmd.append("--deskew")
        code, _ = run([*cmd, str(source), str(target)], tmp, TIMEOUT)
        if code != 0 or not target.exists():
            raise UserError(_ERRORS.get(code, "OCR failed on this file. Try Repair PDF first."))
        return target.read_bytes()


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return
    options = languages()
    language = st.selectbox("Language", options) if len(options) > 1 else options[0]
    mode = st.radio("Pages to read", list(MODES))
    deskew = st.checkbox("Straighten crooked scans")
    ui.process("Run OCR", lambda: ui.pdf_result(
        ocr(file.data, language, MODES[mode], deskew), output_name(file.name, "ocr"),
        "Your PDF is now searchable."),
        "Reading the text. Expect several seconds per page...")
