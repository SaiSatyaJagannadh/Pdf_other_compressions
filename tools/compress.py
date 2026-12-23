"""Compress PDF: presets, or step down until a target size is reached."""
from __future__ import annotations

from collections.abc import Callable, Iterable

import pymupdf
import streamlit as st

import ui
from utils import ghostscript, pdf
from utils.files import human_size
from utils.state import k

PRESETS = {
    "Extreme": ("screen", 72, "Smallest file, lower image quality"),
    "Recommended": ("ebook", 150, "Good quality, good compression"),
    "Low": ("printer", 300, "Best quality, larger file"),
}
# (dpi, JPEG quality), best quality first
GS_STEPS = ((200, 80), (150, 70), (120, 60), (96, 50), (72, 40), (50, 30))
# Up to this much is measured without asking, and the results are kept so choosing one is instant.
AUTO_BYTES = 25 * 1024**2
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
    if before * 0.995 < after < before:
        change = "about the same"
    elif after < before:
        change = f"{(1 - after / before) * 100:.0f}% smaller"
    elif after == before:
        change = "already as small as this setting can make it"
    else:
        change = f"{(after / before - 1) * 100:.0f}% larger"
    return f"{human_size(before)} → {human_size(after)} ({change})"


def _level(file: ui.Upload, preset: str, gray: bool, keep: bool) -> bytes:
    """One file at one level. Remembers the size, and with `keep` the result as well."""
    known = st.session_state.setdefault("work_levels", {})
    _, data = known.get((file.id, preset, gray), (0, None))
    if data is None:
        data = compress_preset(file.data, preset, gray)
        known[file.id, preset, gray] = (len(data), data if keep else None)
    return data


def _sizes(files: list[ui.Upload], gray: bool) -> dict[str, int]:
    """Total size of the files for every level measured so far."""
    known = st.session_state.get("work_levels", {})
    return {p: sum(known[f.id, p, gray][0] for f in files)
            for p in PRESETS if all((f.id, p, gray) in known for f in files)}


def _forget_result() -> None:
    st.session_state.pop("work_result", None)


def _measure_next(files: list[ui.Upload], gray: bool, sizes: dict[str, int]) -> None:
    """Measure one more level, then redraw. Any click interrupts this, and it goes on afterwards."""
    waiting = [p for p in PRESETS if p not in sizes]
    if not waiting:
        return
    small = sum(len(f.data) for f in files) <= AUTO_BYTES
    if not small and not st.session_state.get("work_measure"):
        if not st.button("Show the size for every level", icon=":material/straighten:", key="measure",
                         width="stretch", help="Compresses your files at all three levels. This can take minutes."):
            return
        st.session_state["work_measure"] = True
    with st.spinner(f"Checking the size for {waiting[0]}. You can already choose..."):
        for file in files:
            _level(file, waiting[0], gray, small)
    st.rerun()


def render() -> None:
    """Tool page."""
    files = ui.upload_pdfs()
    if not files:
        return
    before = sum(len(f.data) for f in files)
    with ui.workspace(files):
        # The checkbox is drawn below the levels, but its value is needed for their sizes.
        sizes = _sizes(files, st.session_state.get(k("gray"), False))
        mode = st.radio(
            f"Compression level (your file{'s are' if len(files) > 1 else ' is'} {human_size(before)} now)",
            [*PRESETS, "Target size"], index=1, key=k("level"), on_change=_forget_result,
            captions=[*(f"{text}  \n**{summary(before, sizes[p])}**" if p in sizes else text
                        for p, (_, _, text) in PRESETS.items()), "Fit under a size you choose"],
        )
        if len(sizes) == len(PRESETS) and sizes["Low"] <= sizes["Extreme"] * 1.05:
            st.info("Every level gives about the same size here. Choose **Low** to keep the best quality.")
        target = 0
        if mode == "Target size":
            size_col, unit_col = st.columns([2, 1])
            amount = size_col.number_input("Maximum size", min_value=1.0, value=500.0, step=50.0)
            unit = unit_col.selectbox("Unit", ["KB", "MB"])
            target = int(amount * (1024 if unit == "KB" else 1024**2))
        gray = st.checkbox("Convert to grayscale", key=k("gray"), on_change=_forget_result)
        status = st.empty()

        def job() -> ui.Result:
            notes: set[str] = set()
            after: list[int] = []
            queue = iter(files)  # ui.batch goes through the same files in the same order

            def shrink(data: bytes) -> bytes:
                small = _level(next(queue), mode, gray, before <= AUTO_BYTES) if mode != "Target size" else to_target(data)
                after.append(len(small))
                return small

            def to_target(data: bytes) -> bytes:
                small, fits, rasterized = compress_to_target(data, target, gray, status.caption)
                if not fits:
                    notes.add(f"Could not reach {human_size(target)}. This is the smallest version.")
                if rasterized:
                    notes.add("To get this small, pages were turned into images. Text can no longer be selected.")
                return small

            result = ui.batch(files, shrink, "compressed")
            status.empty()
            result.message = f"{len(files)} files: " * (len(files) > 1) + summary(before, sum(after))
            result.warning = " ".join(sorted(notes))
            return result

        ui.process("Compress PDF", job, "Compressing. Large files can take a few minutes...")
        _measure_next(files, gray, sizes)
