import pymupdf
import pytest

from tests.conftest import make_pdf
from tools.compress import PRESETS, compress_preset, compress_to_target, first_fit, rasterize, summary
from utils.system import find

needs_gs = pytest.mark.skipif(find("gs") is None, reason="Ghostscript not installed")


def test_first_fit_stops_at_first_match():
    calls = []

    def attempt(size):
        return lambda: calls.append(size) or b"x" * size

    data, index, fits = first_fit([attempt(s) for s in (900, 500, 100)], 600)
    assert (len(data), index, fits) == (500, 1, True)
    assert calls == [900, 500]


def test_first_fit_returns_smallest_when_nothing_fits():
    data, index, fits = first_fit([lambda s=s: b"x" * s for s in (900, 300, 400)], 10)
    assert (len(data), index, fits) == (300, 1, False)


def test_already_small_enough_is_untouched():
    data = make_pdf(1)
    assert compress_to_target(data, len(data), gray=False) == (data, True, False)


def test_rasterize_keeps_page_count_and_size(pdf3):
    with pymupdf.open(stream=rasterize(pdf3, 72, 50)) as doc:
        assert doc.page_count == 3
        assert doc[0].rect == pymupdf.paper_rect("a4")


def test_summary():
    assert summary(4 * 1024**2, 1024**2) == "4.00 MB → 1.00 MB (75% smaller)"
    assert summary(100_000, 99_900).endswith("(about the same)")


@needs_gs
@pytest.mark.parametrize("preset", PRESETS)
def test_presets_never_grow(photo_pdf, preset):
    assert len(compress_preset(photo_pdf, preset, gray=False)) <= len(photo_pdf)


@needs_gs
def test_extreme_shrinks_and_gray_is_gray(photo_pdf):
    out = compress_preset(photo_pdf, "Extreme", gray=True)
    assert len(out) < len(photo_pdf) / 4
    with pymupdf.open(stream=out) as doc:
        r, g, b = doc[0].get_pixmap().pixel(200, 200)
        assert max(r, g, b) - min(r, g, b) <= 2


@needs_gs
def test_quality_steps_make_files_smaller(photo_pdf):
    from tools.compress import GS_STEPS
    from utils.ghostscript import compress
    sizes = [len(compress(photo_pdf, "ebook", dpi, q)) for dpi, q in GS_STEPS]
    assert sizes == sorted(sizes, reverse=True)


@needs_gs
@pytest.mark.parametrize("divisor", [2, 10, 20])
def test_target_is_met(photo_pdf, divisor):
    target = len(photo_pdf) // divisor
    data, fits, _ = compress_to_target(photo_pdf, target, gray=False)
    assert fits and len(data) <= target


@needs_gs
def test_impossible_target_reports_failure(photo_pdf):
    data, fits, _ = compress_to_target(photo_pdf, 100, gray=False)
    assert not fits and data.startswith(b"%PDF")
