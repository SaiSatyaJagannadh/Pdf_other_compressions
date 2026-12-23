"""File names, sizes, type checks and ZIP building."""
from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterable
from pathlib import PurePath

_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_OOXML_FOLDER = {"docx": "word/", "pptx": "ppt/", "xlsx": "xl/"}


def output_name(original: str, suffix: str, ext: str = "pdf") -> str:
    """'My file.pdf', 'compressed' -> 'My file_compressed.pdf' (path-safe)."""
    stem = PurePath(original.replace("\\", "/")).stem
    stem = re.sub(r'[\x00-\x1f<>:"/|?*]', "_", stem).strip(" .")[:120] or "file"
    return f"{stem}_{suffix}.{ext}" if suffix else f"{stem}.{ext}"


def human_size(size: int) -> str:
    """1536 -> '1.5 KB'."""
    if size < 1024:
        return f"{size} B"
    if size < 1024**2:
        return f"{size / 1024:.1f} KB"
    return f"{size / 1024**2:.2f} MB"


def looks_like(data: bytes, ext: str) -> bool:
    """Check real content against the extension, so renamed files are rejected."""
    if ext == "pdf":
        return b"%PDF-" in data[:1024]
    if ext in ("jpg", "jpeg"):
        return data[:3] == b"\xff\xd8\xff"
    if ext == "png":
        return data[:8] == b"\x89PNG\r\n\x1a\n"
    if ext in ("doc", "ppt", "xls"):
        return data[:8] == _OLE
    if ext in ("html", "htm"):
        return b"<" in data and b"\x00" not in data[:1024]
    if ext in _OOXML_FOLDER:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                return any(n.startswith(_OOXML_FOLDER[ext]) for n in zf.namelist())
        except zipfile.BadZipFile:
            return False
    return False


def zip_files(files: Iterable[tuple[str, bytes]]) -> bytes:
    """Build a ZIP in memory. Contents are already compressed, so just store them."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for name, data in files:
            zf.writestr(name, data)
    return buf.getvalue()
