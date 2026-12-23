"""Shared fixtures. All sample files are generated, nothing is read from disk."""
import io
import random
import sys
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def make_pdf(pages: int = 3, rotation: int = 0) -> bytes:
    """Text PDF whose pages say 'Page 1', 'Page 2', ..."""
    with pymupdf.open() as doc:
        for number in range(1, pages + 1):
            page = doc.new_page()
            page.insert_text((200, 400), f"Page {number}", fontsize=40)
            page.set_rotation(rotation)
        return doc.tobytes()


def make_image(size: tuple[int, int] = (600, 400), fmt: str = "JPEG", mode: str = "RGB") -> bytes:
    """Noisy picture, so it does not compress to nothing."""
    small = Image.frombytes("RGB", (60, 40), random.Random(1).randbytes(60 * 40 * 3))
    buf = io.BytesIO()
    small.resize(size, Image.Resampling.BICUBIC).convert(mode).save(buf, fmt)
    return buf.getvalue()


def page_texts(data: bytes) -> list[str]:
    with pymupdf.open(stream=data) as doc:
        return [page.get_text().strip() for page in doc]


@pytest.fixture
def pdf3() -> bytes:
    return make_pdf(3)


@pytest.fixture
def photo_pdf() -> bytes:
    """One page filled with a large photo: worth compressing."""
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_image(page.rect, stream=make_image((2400, 3200)))
        return doc.tobytes()
