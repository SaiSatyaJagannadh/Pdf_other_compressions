"""Edit, sign, redact, crop, compare, forms, conversions and workflows."""
import http.server
import io
import threading
import zipfile

import openpyxl
import pikepdf
import pymupdf
import pytest
from PIL import Image, ImageDraw
from pptx import Presentation

from tests.conftest import make_image, make_pdf, page_texts
from tools.compare import compare
from tools.crop import crop, margins_to_box
from tools.edit import edit
from tools.forms import fill, read_fields
from tools.merge import merge
from tools.html_to_pdf import html_to_pdf
from tools.pdf_to_excel import to_xlsx
from tools.pdf_to_markdown import to_markdown
from tools.pdf_to_powerpoint import to_pptx
from tools.redact import redact
from tools.scan import clean
from tools.sign import signature_items
from tools.workflow import run_steps
from utils.errors import UserError
from utils.images import to_png
from utils.overlay import Item
from utils.system import find

ROTATIONS = pytest.mark.parametrize("rotation", [0, 90, 180, 270])


def pixels(data: bytes, page: int = 0) -> Image.Image:
    with pymupdf.open(stream=data) as doc:
        pix = doc[page].get_pixmap()
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def ink(image: Image.Image) -> tuple[float, ...]:
    """Bounding box of everything that is not white, as fractions."""
    box = image.convert("L").point(lambda v: 255 * (v < 250)).getbbox()
    return tuple(v / s for v, s in zip(box, image.size * 2))


def blank(rotation: int = 0) -> bytes:
    with pymupdf.open() as doc:
        doc.new_page().set_rotation(rotation)
        return doc.tobytes()


@ROTATIONS
@pytest.mark.parametrize("kind", ["text", "image", "highlight", "cover"])
def test_items_land_in_the_drawn_box(rotation, kind):
    box = (0.6, 0.1, 0.9, 0.2)
    picture = Image.new("RGB", (300, 60), "blue")
    buf = io.BytesIO()
    picture.save(buf, "PNG")
    out = edit(blank(rotation), [Item(0, kind, box, "Hello there", 20, "#D92D20", image=buf.getvalue())])
    left, top, right, bottom = ink(pixels(out))
    assert left >= 0.59 and top >= 0.09 and right <= 0.91 and bottom <= 0.21
    if kind == "text":
        assert (right - left) * pixels(out).width > (bottom - top) * pixels(out).height  # upright


def test_edit_text_supports_any_script_and_is_not_html():
    out = edit(blank(), [Item(0, "text", (0.1, 0.1, 0.9, 0.3), "<b>నమస్తే</b> नमस्ते", 20)])
    text = page_texts(out)[0]
    assert "<b>" in text


def test_signature_paper_becomes_transparent_and_is_trimmed():
    photo = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(photo).line((100, 150, 300, 160), fill="black", width=8)
    buf = io.BytesIO()
    photo.save(buf, "JPEG", quality=95)
    image = Image.open(io.BytesIO(to_png(buf.getvalue(), clear_paper=True)))
    assert image.width < 230 and image.height < 40 and image.getchannel("A").getextrema()[0] == 0
    out = edit(make_pdf(2), signature_items([0, 1], [0.5, 0.8, 0.9, 0.9], to_png(buf.getvalue(), clear_paper=True)))
    with pymupdf.open(stream=out) as doc:
        assert all(page.get_images() for page in doc)
    typed = edit(make_pdf(1), signature_items([0], [0.5, 0.8, 0.9, 0.9], name="Ada L"))
    assert "Ada L" in page_texts(typed)[0]
    with pytest.raises(UserError, match="empty"):
        buf = io.BytesIO()
        Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(buf, "PNG")
        to_png(buf.getvalue(), clear_paper=True)


@ROTATIONS
def test_redaction_really_removes_text(rotation):
    data = make_pdf(2, rotation)
    out, count = redact(data, {}, ["Page 1"])
    assert count == 1 and "Page 1" not in page_texts(out)[0] and page_texts(out)[1] == "Page 2"
    with pymupdf.open(stream=out) as doc:  # nowhere in the file, not just invisible
        raw = b"".join(doc.xref_stream(x) or b"" for x in range(1, doc.xref_length()) if doc.xref_is_stream(x))
        assert b"Page 1" not in raw and b"Page 1".hex().encode() not in raw.lower()
        assert b"Page 2" in raw or b"Page 2".hex().encode() in raw.lower()  # the check itself can see text
    left, top, right, bottom = ink(pixels(data))
    out, count = redact(data, {0: [[left - .01, top - .01, right + .01, bottom + .01]]}, [])
    assert count == 1 and page_texts(out)[0] == ""
    dark = ink(pixels(out))
    assert dark == pytest.approx((left - .01, top - .01, right + .01, bottom + .01), abs=0.01)


@ROTATIONS
def test_crop_keeps_the_chosen_area_and_can_be_repeated(rotation):
    data = edit(blank(rotation), [Item(0, "cover", (0.5, 0.25, 0.75, 0.5), color="#0000FF")])
    out = crop(data, [0.5, 0.25, 1, 0.75])
    assert ink(pixels(out)) == pytest.approx((0, 0, 0.5, 0.5), abs=0.02)
    again = crop(out, [0, 0, 0.5, 0.5])
    assert ink(pixels(again)) == pytest.approx((0, 0, 1, 1), abs=0.02)


def test_crop_margins():
    assert margins_to_box(200, 100, (20, 10, 20, 10)) == [0.1, 0.1, 0.9, 0.9]
    with pytest.raises(UserError):
        margins_to_box(100, 100, (60, 0, 60, 0))


def test_compare_finds_changed_words():
    def doc(text):
        with pymupdf.open() as d:
            d.new_page().insert_text((72, 72), text)
            return d.tobytes()
    out, removed, added = compare(doc("the quick brown fox"), doc("the slow brown fox jumps"))
    assert (removed, added) == (1, 2)
    with pymupdf.open(stream=out) as d:
        assert d[0].rect.width > 1190
    assert compare(make_pdf(2), make_pdf(2))[1:] == (0, 0)
    with pytest.raises(UserError, match="no text"):
        compare(blank(), make_pdf(1))


def make_form() -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        for i, (kind, name, extra) in enumerate([
            (pymupdf.PDF_WIDGET_TYPE_TEXT, "name", {}),
            (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "agree", {}),
            (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "color", {"choice_values": ["red", "green"]}),
        ]):
            w = pymupdf.Widget()
            w.field_type, w.field_name, w.rect = kind, name, pymupdf.Rect(72, 72 + 40 * i, 272, 92 + 40 * i)
            for key, value in extra.items():
                setattr(w, key, value)
            page.add_widget(w)
        return doc.tobytes()


def test_fill_form():
    form = make_form()
    assert set(read_fields(form)) == {"name", "agree", "color"}
    assert read_fields(form)["color"]["options"] == ["red", "green"]
    filled = fill(form, {"name": "Ada", "agree": True, "color": "green"}, flatten=False)
    values = {n: f["value"] for n, f in read_fields(filled).items()}
    assert values["name"] == "Ada" and values["color"] == "green" and values["agree"] not in ("Off", False)
    locked = fill(form, {"name": "Ada"}, flatten=True)
    assert not read_fields(locked) and "Ada" in page_texts(locked)[0]


def test_html_to_pdf_ignores_scripts_and_paginates():
    out = html_to_pdf("<h1>Title</h1><script>evil()</script><p>word </p>" + "<p>line</p>" * 200)
    texts = page_texts(out)
    assert "Title" in texts[0] and "evil" not in " ".join(texts) and len(texts) > 2
    with pytest.raises(UserError):
        html_to_pdf("<div></div>")


def _table() -> bytes:
    rows = [["Item", "Price"], ["Pen", "1,234.50"], ["007", "=1+1"]]
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 60), "Big heading", fontsize=28)
        page.insert_text((72, 90), "Plain body text that is the most common size on this page.", fontsize=11)
        page.insert_text((72, 110), "• first bullet", fontsize=11, fontname="helv", encoding=0)
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                cell = pymupdf.Rect(72 + 120 * c, 140 + 24 * r, 192 + 120 * c, 164 + 24 * r)
                page.draw_rect(cell)
                page.insert_text(cell.bl + (6, -7), text, fontsize=11)
        return doc.tobytes()


def test_pdf_to_excel():
    data, count = to_xlsx(_table())
    sheet = openpyxl.load_workbook(io.BytesIO(data)).worksheets[0]
    assert count == 1
    assert [[c.value for c in row] for row in sheet.rows] == [["Item", "Price"], ["Pen", 1234.5], ["007", "=1+1"]]
    assert sheet["B3"].data_type == "s"  # text, not a formula
    with pytest.raises(UserError, match="No tables"):
        to_xlsx(make_pdf(1))


def test_pdf_to_markdown():
    text = to_markdown(_table())
    assert "# Big heading" in text and "Plain body text" in text
    assert "|Pen|1,234.50|" in text.replace(" ", "") and text.count("Pen") == 1


@ROTATIONS
def test_pdf_to_powerpoint_has_editable_text(rotation):
    page = edit(blank(rotation), [Item(0, "text", (0.2, 0.2, 0.8, 0.4), "Slide text", 30)])
    deck = Presentation(io.BytesIO(to_pptx(merge([page, page]))))
    assert len(deck.slides) == 2
    texts = [s.text_frame.text for s in deck.slides[1].shapes if s.has_text_frame]
    assert texts == ["Slide text"]
    picture = next(s for s in deck.slides[1].shapes if s.shape_type == 13)
    with Image.open(io.BytesIO(picture.image.blob)) as background:
        assert background.convert("L").getextrema()[0] > 250  # the text is not in the picture as well


def test_scan_cleanup():
    image = Image.open(io.BytesIO(clean(make_image())))
    assert image.mode == "L" and image.getextrema() == (0, 255)


def test_workflow_runs_steps_in_order():
    from tools.page_numbers import add_numbers
    from tools.rotate import rotate
    out = run_steps(make_pdf(2), [lambda d: rotate(d, 90), lambda d: add_numbers(d, "Top left", 12, 7)])
    with pymupdf.open(stream=out) as doc:
        assert doc[0].rotation == 90 and "7" in doc[0].get_text()


@pytest.mark.skipif(find("gs") is None or find("tesseract") is None, reason="Ghostscript not installed")
def test_pdfa():
    from tools.pdf_to_pdfa import to_pdfa
    with pikepdf.open(io.BytesIO(to_pdfa(make_pdf(2)))) as doc:
        with doc.open_metadata() as meta:
            assert meta.pdfa_status == "2B"


@pytest.mark.skipif(find("soffice") is None, reason="LibreOffice not installed")
def test_office_files_cannot_make_the_server_fetch_links():
    from docx import Document

    from tools.office_to_pdf import office_to_pdf
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_error(404)

        do_HEAD = do_OPTIONS = do_PROPFIND = do_GET

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    document = Document()
    document.add_paragraph("Visible text")
    document.add_picture(io.BytesIO(make_image()))
    buf = io.BytesIO()
    document.save(buf)
    evil = io.BytesIO()
    with zipfile.ZipFile(buf) as src, zipfile.ZipFile(evil, "w") as dst:
        for name in src.namelist():
            part = src.read(name)
            if name == "word/document.xml":
                part = part.replace(b"r:embed=", b"r:link=")
            if name.endswith("document.xml.rels"):
                part = part.replace(b'Target="media/image1.jpg"',
                                    f'TargetMode="External" Target="http://127.0.0.1:{server.server_port}/x.jpg"'.encode())
            dst.writestr(name, part)
    out = office_to_pdf(evil.getvalue(), "docx")
    server.shutdown()
    assert "Visible text" in page_texts(out)[0]
    assert hits == []
