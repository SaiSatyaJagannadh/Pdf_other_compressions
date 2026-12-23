"""PDF tables to Excel."""
from __future__ import annotations

import io
import re

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font

import ui
from utils import pdf
from utils.errors import UserError
from utils.files import output_name

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_NUMBER = re.compile(r"-?(\d{1,3}(,\d{3})+|0|[1-9]\d{0,14})(\.\d+)?")


def _value(text: str) -> str | float | int:
    """Plain numbers become numbers. IDs with leading zeros and formulas stay text."""
    text = ILLEGAL_CHARACTERS_RE.sub("", text).strip()
    if _NUMBER.fullmatch(text):
        number = float(text.replace(",", ""))
        return int(number) if "." not in text else number
    return text


def to_xlsx(data: bytes) -> tuple[bytes, int]:
    """One sheet per table. Returns (workbook, number of tables)."""
    book = Workbook()
    book.remove(book.active)
    with pdf.open_doc(data) as doc:
        for page in doc:
            for number, (_, rows) in enumerate(pdf.find_tables(page), 1):
                sheet = book.create_sheet(f"Page {page.number + 1} table {number}")
                for r, row in enumerate(rows, 1):
                    for c, text in enumerate(row, 1):
                        cell = sheet.cell(r, c)
                        cell.value = _value(text)
                        if isinstance(cell.value, str):
                            cell.data_type = "s"  # never let "=..." from a PDF become a live formula
                        if r == 1:
                            cell.font = Font(bold=True)
    if not book.worksheets:
        raise UserError("No tables were found. If this is a scan, use OCR PDF first.")
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue(), len(book.worksheets)


def render() -> None:
    """Tool page."""
    file = ui.upload_pdf()
    if file is None:
        return

    def job() -> ui.Result:
        data, count = to_xlsx(file.data)
        return ui.Result(data, output_name(file.name, "", "xlsx"), XLSX, f"Found {count} table(s).",
                         "Tables without lines between the cells may be missed.")

    with ui.workspace([file]):
        ui.process("Convert to Excel", job)
