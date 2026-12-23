"""Repair PDF."""
from __future__ import annotations

import io

import pikepdf

import ui
from utils import pdf
from utils.errors import ENCRYPTED, UserError
from utils.files import output_name


def repair(data: bytes) -> tuple[bytes, int]:
    """Rebuild with qpdf (through pikepdf), then MuPDF. Returns (pdf, page count)."""
    try:
        with pikepdf.open(io.BytesIO(data)) as doc:
            if len(doc.pages):
                return pdf.save_pike(doc), len(doc.pages)
    except pikepdf.PasswordError:
        raise UserError(ENCRYPTED) from None
    except Exception:  # damaged beyond what qpdf handles; MuPDF is more forgiving
        pass
    try:
        with pdf.open_doc(data) as doc:
            return pdf.save_doc(doc), doc.page_count
    except UserError as exc:
        if str(exc) == ENCRYPTED:
            raise
    except Exception:
        pass
    raise UserError("This file is too damaged to repair.")


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf(check=False)
    if file is None:
        return

    def job() -> ui.Result:
        data, pages = repair(file.data)
        return ui.pdf_result(data, output_name(file.name, "repaired"), f"Recovered {pages} page(s).",
                             "Check that nothing is missing: badly damaged pages may be blank or lost.")

    ui.process("Repair PDF", job)
