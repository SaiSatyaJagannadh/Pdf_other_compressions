"""System binaries: detection, and running them safely."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import streamlit as st

from utils.errors import UserError

FRIENDLY = {"gs": "Ghostscript", "soffice": "LibreOffice", "tesseract": "Tesseract OCR"}
_MAC_SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"


@lru_cache(maxsize=None)
def find(binary: str) -> str | None:
    """Full path of a binary, or None when it is not installed."""
    path = shutil.which(binary)
    if path is None and binary == "soffice" and os.path.exists(_MAC_SOFFICE):
        return _MAC_SOFFICE
    return path


def missing(binaries: tuple[str, ...]) -> list[str]:
    """Human-readable names of the given binaries that are not installed."""
    return [FRIENDLY.get(b, b) for b in binaries if find(b) is None]


def run(cmd: list[str], tmp: Path, timeout: int) -> tuple[int, str]:
    """Run a command and return (exit code, output). Output must never be logged.

    TMPDIR points into `tmp` so the program's own scratch files are deleted too,
    and the whole process group is killed on timeout or if the script is stopped.
    """
    env = {**os.environ, "TMPDIR": str(tmp), "TEMP": str(tmp), "OMP_THREAD_LIMIT": "1"}
    proc = subprocess.Popen(
        cmd, cwd=tmp, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
    )
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                out, _ = proc.communicate(timeout=0.3)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > deadline:
                    raise UserError(
                        f"This took longer than {timeout // 60} minutes and was stopped. "
                        "Try a smaller file, or split it first."
                    ) from None
                # Streamlit can only leave this page when the script touches it. Without this,
                # clicking another tool would hang until the program is done.
                st.session_state.get("tool")
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()
    return proc.returncode, out.decode("utf-8", "replace")
