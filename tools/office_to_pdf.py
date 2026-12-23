"""Word / PowerPoint / Excel to PDF."""
from __future__ import annotations

import ui
from utils.errors import UserError
from utils.files import output_name
from utils.system import find, run
from utils.temp import temp_dir

TYPES = ["docx", "doc", "pptx", "ppt", "xlsx", "xls"]
TIMEOUT = 300


def office_to_pdf(data: bytes, ext: str) -> bytes:
    """Convert with headless LibreOffice, using a throwaway profile."""
    with temp_dir() as tmp:
        source = tmp / f"input.{ext}"
        source.write_bytes(data)
        run([
            find("soffice") or "soffice", f"-env:UserInstallation={(tmp / 'profile').as_uri()}",
            "--headless", "--norestore", "--convert-to", "pdf", "--outdir", str(tmp), str(source),
        ], tmp, TIMEOUT)
        result = tmp / "input.pdf"
        if not result.exists():  # LibreOffice exits with 0 even when it fails
            raise UserError("LibreOffice could not convert this file. It may be damaged or password-protected.")
        return result.read_bytes()


def render() -> None:
    """Tool page."""
    files = ui.upload(TYPES)
    if not files:
        return
    file = files[0]
    ext = file.name.rsplit(".", 1)[-1].lower()
    ui.process("Convert to PDF", lambda: ui.pdf_result(
        office_to_pdf(file.data, ext), output_name(file.name, "")),
        "Converting. The first conversion is the slowest...")
