"""Temporary directory that is always deleted, even on errors."""
from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def temp_dir() -> Iterator[Path]:
    """Yield a private temporary directory and delete it in a finally block."""
    tmp = tempfile.TemporaryDirectory(prefix="pdfkit_", ignore_cleanup_errors=True)
    try:
        yield Path(tmp.name)
    finally:
        tmp.cleanup()
