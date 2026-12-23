"""Compress PDF: presets, or step down until a target size is reached."""
from __future__ import annotations

from collections.abc import Callable, Iterable

import pymupdf
import streamlit as st

import ui
from utils import ghostscript, pdf
from utils.files import human_size

PRESETS = {
    "Extreme": ("screen", 72, "Smallest file, lower image quality"),
    "Recommended": ("ebook", 150, "Good quality, good compression"),
    "Low": ("printer", 300, "Best quality, larger file"),
}
# (dpi, JPEG quality), best quality first
GS_STEPS = ((200, 80), (150, 70), (120, 60), (96, 50), (72, 40), (50, 30))
RASTER_STEPS = ((150, 60), (120, 50), (100, 45), (72, 35), (50, 25), (36, 20))

Attempt = Callable[[], bytes]


def first_fit(attempts: Iterable[Attempt], target: int) -> tuple[bytes, int, bool]:
    """Run attempts until one is <= target bytes.

    Returns (data, attempt index, fits). When none fits, returns the smallest one.
    """
    best: tuple[bytes, int] | None = None
    for index, attempt in enumerate(attempts):
        data = attempt()
        if len(data) <= target:
            return data, index, True
        if best is None or len(data) < len(best[0]):
            best = (data, index)
    if best is None:
        raise ValueError("no attempts given")
    return best[0], best[1], False


def rasterize(data: bytes, dpi: int, quality: int, gray: bool = False) -> bytes:
    """Rebuild the PDF from JPEG pictures of its pages."""
    with pdf.open_doc(data) as src, pymupdf.open() as out:
        for page in src:
            jpeg = pdf.render(page, dpi, gray).tobytes("jpeg", jpg_quality=quality)
            new = out.new_page(width=page.rect.width, height=page.rect.height)
            new.insert_image(new.rect, stream=jpeg)
        return pdf.save_doc(out)


def lossless(data: bytes) -> bytes:
    """Repack the file structure without touching any content."""
    with pdf.open_pike(data) as doc:
        return pdf.save_pike(doc)


def compress_preset(data: bytes, preset: str, gray: bool) -> bytes:
    """Smallest of: Ghostscript, lossless repack, original. Gray always uses Ghostscript."""
    setting, dpi, _ = PRESETS[preset]
    result = ghostscript.compress(data, setting, dpi, gray=gray)
    return result if gray else min(result, lossless(data), data, key=len)


def compress_to_target(
    data: bytes, target: int, gray: bool, progress: Callable[[str], object] = lambda _: None
) -> tuple[bytes, bool, bool]:
    """Return (data, fits target, pages were turned into images)."""

    def step(label: str, work: Attempt) -> Attempt:
        def attempt() -> bytes:
            progress(label)
            return work()
        return attempt

    attempts: list[Attempt] = []
    if not gray:
        attempts += [lambda: data, lambda: lossless(data)]
    attempts += [
        step(f"Trying {dpi} DPI, quality {q}",
             lambda dpi=dpi, q=q: ghostscript.compress(data, "ebook", dpi, q, gray))
        for dpi, q in GS_STEPS
    ]
    raster_from = len(attempts)
    attempts += [
        step(f"Turning pages into images: {dpi} DPI, quality {q}",
             lambda dpi=dpi, q=q: rasterize(data, dpi, q, gray))
        for dpi, q in RASTER_STEPS
    ]
    result, index, fits = first_fit(attempts, target)
    return result, fits, index >= raster_from


def summary(before: int, after: int) -> str:
    """'4.00 MB → 1.00 MB (75% smaller)'."""
    if after < before:
        change = f"{(1 - after / before) * 100:.0f}% smaller"
    elif after == before:
        change = "already as small as this setting can make it"
    else:
        change = f"{(after / before - 1) * 100:.0f}% larger"
    return f"{human_size(before)} → {human_size(after)} ({change})"


def render() -> None:
    """Tool page."""
    files = ui.upload_pdfs()
    if not files:
        return
    with ui.workspace(files):
        mode = st.radio(
            "Compression level", [*PRESETS, "Target size"], index=1,
            captions=[*(p[2] for p in PRESETS.values()), "Fit under a size you choose"],
        )
        target = 0
        if mode == "Target size":
            size_col, unit_col = st.columns([2, 1])
            amount = size_col.number_input("Maximum size", min_value=1.0, value=500.0, step=50.0)
            unit = unit_col.selectbox("Unit", ["KB", "MB"])
            target = int(amount * (1024 if unit == "KB" else 1024**2))
        gray = st.checkbox("Convert to grayscale")
        status = st.empty()

        def job() -> ui.Result:
            notes: set[str] = set()

            def shrink(data: bytes) -> bytes:
                if mode != "Target size":
                    return compress_preset(data, mode, gray)
                small, fits, rasterized = compress_to_target(data, target, gray, status.caption)
                if not fits:
                    notes.add(f"Could not reach {human_size(target)}. This is the smallest version.")
                if rasterized:
                    notes.add("To get this small, pages were turned into images. Text can no longer be selected.")
                return small

            result = ui.batch(files, shrink, "compressed")
            status.empty()
            if len(files) == 1:
                result.message = summary(len(files[0].data), len(result.data))
            else:
                result.message = f"{len(files)} files: " + summary(
                    sum(len(f.data) for f in files), len(result.data))
            result.warning = " ".join(sorted(notes))
            return result

        ui.process("Compress PDF", job, "Compressing. Large files can take a few minutes...")
