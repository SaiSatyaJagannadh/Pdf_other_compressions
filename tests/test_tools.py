"""Every tool's core function, on real generated files."""
import io
import zipfile

import pikepdf
import pymupdf
import pytest
from PIL import Image

from tests.conftest import make_image, make_pdf, page_texts
from tools.extract import extract_images, extract_text
from tools.image_to_pdf import A4, images_to_pdf
from tools.merge import merge
from tools.metadata import write_metadata
from tools.page_numbers import add_numbers
from tools.pdf_to_image import pages_to_images
from tools.pdf_to_word import to_docx
from tools.protect import protect
from tools.repair import repair
from tools.rotate import rotate
from tools.split import split
from tools.unlock import unlock
from tools.watermark import image_watermark, text_watermark
from utils import pdf
from utils.errors import UserError
from utils.files import looks_like, output_name
from utils.system import find
from utils.temp import temp_dir


def test_merge_keeps_order(pdf3):
    assert page_texts(merge([make_pdf(1), pdf3])) == ["Page 1", "Page 1", "Page 2", "Page 3"]


def test_merge_accepts_slightly_damaged_files(pdf3):
    broken = pdf3[: pdf3.rindex(b"startxref")]
    assert len(page_texts(merge([broken, pdf3]))) == 6


def test_merge_keeps_bookmarks(pdf3):
    with pymupdf.open(stream=pdf3) as doc:
        doc.set_toc([[1, "Intro", 2]])
        marked = doc.tobytes()
    with pymupdf.open(stream=merge([pdf3, marked])) as doc:
        assert [entry[1:3] for entry in doc.get_toc()] == [["Intro", 5]]


def test_split(pdf3):
    assert [page_texts(p) for p in split(pdf3, [[0, 1], [2]])] == [["Page 1", "Page 2"], ["Page 3"]]


def test_build_reorders_and_rotates(pdf3):
    with pdf.open_pike(pdf3) as src:
        out = pdf.build(src, [(2, 0), (0, 90)])
    assert page_texts(out) == ["Page 3", "Page 1"]
    with pymupdf.open(stream=out) as doc:
        assert [p.rotation for p in doc] == [0, 90]


def test_rotate_selected(pdf3):
    with pymupdf.open(stream=rotate(pdf3, 270, [1])) as doc:
        assert [p.rotation for p in doc] == [0, 270, 0]


@pytest.mark.parametrize("fmt", ["jpg", "png"])
def test_pdf_to_images(pdf3, fmt):
    images = list(pages_to_images(pdf3, fmt, 72))
    assert len(images) == 3 and all(looks_like(i, fmt) for i in images)


def test_render_caps_memory():
    with pymupdf.open() as doc:
        pix = pdf.render(doc.new_page(width=10_000, height=10_000), 600)
        assert pix.width * pix.height <= pdf.MAX_PIXELS * 1.01


def test_images_to_pdf():
    images = [make_image(), make_image((400, 600), "PNG", "RGBA")]
    with pymupdf.open(stream=images_to_pdf(images, A4, 20)) as doc:
        assert doc[0].rect.width > doc[0].rect.height  # landscape photo, landscape paper
        assert doc[1].rect.width < doc[1].rect.height
    with pymupdf.open(stream=images_to_pdf(images[:1], None, 0)) as doc:
        assert tuple(doc[0].rect) == (0, 0, 450, 300)


def test_phone_photo_is_upright():
    exif = Image.Exif()
    exif[0x0112] = 6  # camera held sideways
    buf = io.BytesIO()
    Image.new("RGB", (600, 400), "red").save(buf, "JPEG", exif=exif)
    with pymupdf.open(stream=images_to_pdf([buf.getvalue()], None, 0)) as doc:
        assert doc[0].rect.height > doc[0].rect.width


def test_pdf_to_word(pdf3):
    data = to_docx(pdf3)
    assert looks_like(data, "docx")
    assert b"Page 2" in zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml")


def test_extract(pdf3, photo_pdf):
    assert "Page 2" in extract_text(pdf3)
    assert extract_text(photo_pdf) == ""
    images = extract_images(photo_pdf)
    assert len(images) == 1 and Image.open(io.BytesIO(images[0][1])).size == (2400, 3200)


def _dark_box(data: bytes) -> tuple[float, float, float, float]:
    """Bounding box of non-white pixels as seen by a reader, as fractions of the page."""
    with pymupdf.open(stream=data) as doc:
        pix = doc[0].get_pixmap(colorspace=pymupdf.csGRAY)
    box = Image.frombytes("L", (pix.width, pix.height), pix.samples).point(lambda v: 255 * (v < 250)).getbbox()
    return box[0] / pix.width, box[1] / pix.height, box[2] / pix.width, box[3] / pix.height


def _blank(rotation: int) -> bytes:
    with pymupdf.open() as doc:
        doc.new_page().set_rotation(rotation)
        return doc.tobytes()


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_stamps_land_where_asked_on_rotated_pages(rotation):
    left, top, right, bottom = _dark_box(add_numbers(_blank(rotation), "Bottom right", 12, 1000))
    assert left > 0.85 and top > 0.9 and right <= 1 and bottom <= 1
    assert (right - left) > (bottom - top)  # reads horizontally

    buf = io.BytesIO()
    Image.new("RGB", (300, 100), "blue").save(buf, "PNG")
    left, top, right, bottom = _dark_box(
        image_watermark(_blank(rotation), buf.getvalue(), "Top left", 0.3, 0, 1))
    assert right < 0.4 and bottom < 0.25
    assert (right - left) == pytest.approx(0.3, abs=0.02)


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_image_watermark_is_upright(rotation):
    picture = Image.new("RGB", (200, 200), "blue")
    picture.paste("red", (0, 0, 200, 100))  # red on top
    buf = io.BytesIO()
    picture.save(buf, "PNG")
    out = image_watermark(_blank(rotation), buf.getvalue(), "Center", 0.5, 0, 1)
    with pymupdf.open(stream=out) as doc:
        pix = doc[0].get_pixmap()
    x, y, off = pix.width // 2, pix.height // 2, pix.width // 8
    assert pix.pixel(x, y - off)[0] > 200 and pix.pixel(x, y + off)[2] > 200


@pytest.mark.parametrize("rotation", [0, 90])
def test_text_watermark_rises_to_the_right(rotation):
    out = text_watermark(_blank(rotation), "CONFIDENTIAL", "Center", 40, 45, 1, "#000000")
    with pymupdf.open(stream=out) as doc:
        pix = doc[0].get_pixmap(colorspace=pymupdf.csGRAY)
    image = Image.frombytes("L", (pix.width, pix.height), pix.samples).point(lambda v: 255 * (v < 250))
    x, y = pix.width // 2, pix.height // 2
    assert image.crop((x, 0, pix.width, y)).getbbox()  # top right has ink
    assert not image.crop((0, 0, x - 40, y - 40)).getbbox()  # top left has none


def test_watermark_rejects_unsupported_letters(pdf3):
    with pytest.raises(UserError, match="Latin"):
        text_watermark(pdf3, "రహస్యం", "Center", 40, 0, 1, "#000000")


def test_protect_and_unlock(pdf3):
    locked = protect(pdf3, "s3cret")
    with pytest.raises(UserError, match="Use Unlock first"):
        pdf.open_doc(locked)
    with pytest.raises(UserError, match="Wrong password"):
        unlock(locked, "nope")
    with pytest.raises(UserError, match="no password"):
        unlock(pdf3, "")
    assert len(page_texts(unlock(locked, "s3cret"))) == 3


def test_metadata(pdf3):
    edited = write_metadata(pdf3, {"title": "Tïtle", "author": "A", "subject": "", "keywords": "k"})
    with pymupdf.open(stream=edited) as doc:
        assert doc.metadata["title"] == "Tïtle"
    with pikepdf.open(io.BytesIO(write_metadata(edited, None))) as doc:
        assert not dict(doc.docinfo) and "/Metadata" not in doc.Root


def test_repair(pdf3):
    broken = pdf3[: pdf3.rindex(b"startxref")]  # cut off like an interrupted download
    data, pages = repair(broken)
    assert pages == 3 and page_texts(data) == ["Page 1", "Page 2", "Page 3"]
    with pytest.raises(UserError, match="too damaged"):
        repair(b"not a pdf at all")


def test_type_check_and_names(pdf3):
    assert looks_like(pdf3, "pdf") and not looks_like(b"MZ fake", "pdf")
    assert not looks_like(make_image(), "png") and not looks_like(pdf3, "docx")
    assert output_name("report.v2.pdf", "compressed") == "report.v2_compressed.pdf"
    assert output_name("../../etc/pass:wd.pdf", "x") == "pass_wd_x.pdf"


def test_temp_dir_is_deleted_on_error():
    with pytest.raises(RuntimeError):
        with temp_dir() as tmp:
            (tmp / "f").write_bytes(b"x")
            raise RuntimeError
    assert not tmp.exists()


@pytest.mark.skipif(find("soffice") is None, reason="LibreOffice not installed")
def test_office_to_pdf(pdf3):
    from tools.office_to_pdf import office_to_pdf
    assert "Page 1" in extract_text(office_to_pdf(to_docx(pdf3), "docx"))


@pytest.mark.skipif(find("tesseract") is None or find("gs") is None, reason="OCR tools not installed")
def test_ocr(pdf3):
    from tools.compress import rasterize
    from tools.ocr import ocr
    scan = rasterize(pdf3, 150, 80)
    assert extract_text(scan) == ""
    assert "Page 2" in extract_text(ocr(scan))
