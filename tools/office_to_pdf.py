"""Word / PowerPoint / Excel to PDF."""
from __future__ import annotations

import streamlit as st

import ui
from utils.errors import UserError
from utils.system import find, run
from utils.temp import temp_dir

TYPES = {
    "word_to_pdf": ["docx", "doc"],
    "powerpoint_to_pdf": ["pptx", "ppt"],
    "excel_to_pdf": ["xlsx", "xls"],
}
TIMEOUT = 300
# Documents may link to remote pictures; never let a file make this server fetch them.
_PROFILE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item>
</oor:items>"""


def office_to_pdf(data: bytes, ext: str) -> bytes:
    """Convert with headless LibreOffice, using a throwaway profile."""
    with temp_dir() as tmp:
        source = tmp / f"input.{ext}"
        source.write_bytes(data)
        user = tmp / "profile" / "user"
        user.mkdir(parents=True)
        (user / "registrymodifications.xcu").write_text(_PROFILE, encoding="utf-8")
        run([
            find("soffice") or "soffice", f"-env:UserInstallation={(tmp / 'profile').as_uri()}",
            "--headless", "--norestore", "--convert-to", "pdf", "--outdir", str(tmp), str(source),
        ], tmp, TIMEOUT)
        result = tmp / "input.pdf"
        if not result.exists():  # LibreOffice exits with 0 even when it fails
            raise UserError("LibreOffice could not convert this file. It may be damaged or password-protected.")
        return result.read_bytes()


def render() -> None:
    """Tool page, shared by the Word, PowerPoint and Excel cards."""
    files = ui.upload(TYPES[st.session_state["tool"]], multiple=True)
    if not files:
        return
    with ui.workspace(files):
        def convert(data: bytes) -> bytes:
            ext = next(f.name for f in files if f.data is data).rsplit(".", 1)[-1].lower()
            return office_to_pdf(data, ext)

        ui.process("Convert to PDF", lambda: ui.batch(files, convert, ""),
                   "Converting. The first conversion is the slowest...")
