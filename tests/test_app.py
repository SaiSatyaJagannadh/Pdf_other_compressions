"""Login rules and every page, driven through Streamlit's own test runner."""
import io
import re
import time
import zipfile

import bcrypt
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import auth
from tests.conftest import make_image, make_pdf, page_texts
from tests.test_new_tools import _table, make_form
from tools import BY_SLUG, TOOLS
from tools.protect import protect
from utils.system import missing

PASSWORD = "test-only-password"
HASH = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode()


@pytest.fixture(autouse=True)
def login_on(monkeypatch):
    monkeypatch.setattr(auth, "REQUIRE_LOGIN", True)


@pytest.fixture
def app() -> AppTest:
    auth._attempts.clear()
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.secrets["auth"] = {"username": "me", "password_hash": HASH}
    return at.run()


def login(at: AppTest, password: str = PASSWORD) -> AppTest:
    at.text_input[0].input("me")
    at.text_input[1].input(password)
    return at.button[0].click().run()


def keys(at: AppTest) -> set[str]:
    return {b.key for b in at.button}


def test_nothing_is_visible_before_login(app):
    assert not any(str(k).startswith("open_") for k in keys(app))


def test_login_shows_tools_and_logout_hides_them(app):
    login(app)
    assert not app.exception
    assert {f"open_{t.slug}" for t in TOOLS if not missing(t.needs)} <= keys(app)
    app.button(key="logout").click().run()
    assert "logout" not in keys(app)


@pytest.mark.parametrize("secrets, message", [
    ({}, "No secrets|\\[auth\\]"),
    ({"username": "me", "password_hash": HASH}, "\\[auth\\]"),
    ({"auth": {"username": "me"}}, "password_hash"),
    ({"auth": {"username": "me", "password_hash": "my-plain-password"}}, "not a real bcrypt hash"),
    ({"auth": {"username": "me", "password_hash": "$2b$12$...long text..."}}, "not a real bcrypt hash"),
])
def test_bad_secrets_are_explained_without_leaking(secrets, message):
    at = AppTest.from_file("../app.py", default_timeout=30)
    for key, value in secrets.items():
        at.secrets[key] = value
    at.run()
    assert not at.exception and not at.text_input
    assert re.search(message, at.error[0].value)
    assert "my-plain-password" not in at.error[0].value


def test_open_mode_shows_tools_without_login_and_still_wipes_idle_files(monkeypatch):
    monkeypatch.setattr(auth, "REQUIRE_LOGIN", False)
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.exception and not at.error
    assert "open_merge" in keys(at) and "logout" not in keys(at)
    at.button(key="open_rotate").click().run()
    at.session_state["work_result"] = "x"
    at.session_state["last_seen"] = time.time() - auth.IDLE_SECONDS - 1
    # A timer tick is not activity: only a fresh session may start its clock.
    monkeypatch.setattr(auth, "touch", lambda: st.session_state.setdefault("last_seen", time.time()))
    at.run()
    assert "work_result" not in at.session_state


def test_lockout_after_five_failures_survives_a_new_session(app):
    for _ in range(5):
        login(app, "wrong")
    assert "locked" in app.error[0].value
    fresh = AppTest.from_file("../app.py", default_timeout=30)
    fresh.secrets["auth"] = {"username": "me", "password_hash": HASH}
    login(fresh.run())
    assert "Too many failed attempts" in fresh.error[0].value


def test_idle_session_is_logged_out(app):
    login(app)
    app.session_state["last_seen"] = time.time() - auth.IDLE_SECONDS - 1
    app.run()
    assert "logout" not in keys(app) and "inactivity" in app.info[0].value


@pytest.mark.parametrize("tool", TOOLS, ids=lambda t: t.slug)
def test_every_tool_page_opens(app, tool):
    login(app)
    if missing(tool.needs):
        pytest.skip("system binary not installed")
    app.button(key=f"open_{tool.slug}").click().run()
    assert f"<h1>{tool.name}</h1>" in "".join(m.value for m in app.markdown)
    assert not app.exception and not app.error


def _office_file() -> bytes:
    from tools.pdf_to_word import to_docx
    return to_docx(make_pdf(1))


def _slides() -> bytes:
    from tools.pdf_to_powerpoint import to_pptx
    return to_pptx(make_pdf(1))


def _sheet() -> bytes:
    from tools.pdf_to_excel import to_xlsx
    return to_xlsx(_table())[0]


ONE = [("a.pdf", make_pdf(3))]
# slug -> (uploads, text fields to fill, expected output name)
FLOWS = {
    "compress": (ONE, {}, "a_compressed.pdf"),
    "ocr": ([("a.pdf", make_pdf(1))], {}, "a_ocr.pdf"),
    "repair": ([("a.pdf", make_pdf(2)[:-40])], {}, "a_repaired.pdf"),
    "merge": ([("a.pdf", make_pdf(1)), ("b.pdf", make_pdf(2))], {}, "a_merged.pdf"),
    "split": (ONE, {"Page ranges": "1,2-3"}, "a_split.zip"),
    "organize": (ONE, {}, "a_organized.pdf"),
    "rotate": (ONE, {}, "a_rotated.pdf"),
    "pdf_to_image": (ONE, {}, "a_jpg.zip"),
    "image_to_pdf": ([("a.jpg", make_image())], {}, "a.pdf"),
    "pdf_to_word": (ONE, {}, "a.docx"),
    "pdf_to_powerpoint": (ONE, {}, "a.pptx"),
    "pdf_to_excel": ([("a.pdf", _table())], {}, "a.xlsx"),
    "pdf_to_markdown": (ONE, {}, "a.md"),
    "pdf_to_pdfa": (ONE, {}, "a_pdfa.pdf"),
    "word_to_pdf": ([("a.docx", _office_file)], {}, "a.pdf"),
    "powerpoint_to_pdf": ([("a.pptx", _slides)], {}, "a.pdf"),
    "excel_to_pdf": ([("a.xlsx", _sheet)], {}, "a.pdf"),
    "html_to_pdf": ([("a.html", b"<h1>Hello</h1>")], {}, "a.pdf"),
    "extract": (ONE, {}, "a_text.txt"),
    "page_numbers": (ONE, {}, "a_numbered.pdf"),
    "watermark": (ONE, {}, "a_watermarked.pdf"),
    "metadata": (ONE, {"Title": "New"}, "a_metadata.pdf"),
    "protect": (ONE, {"Password": "pw", "Repeat password": "pw"}, "a_protected.pdf"),
    "unlock": ([("a.pdf", protect(make_pdf(1), "pw"))], {"Password of this PDF": "pw"}, "a_unlocked.pdf"),
    "redact": (ONE, {"Words or phrases to remove everywhere (one per line)": "Page 2"}, "a_redacted.pdf"),
    "forms": ([("a.pdf", make_form())], {"name (page 1)": "Ada"}, "a_filled.pdf"),
}
# These need a second uploader, a camera, a drawn box or a menu choice; tested one by one below.
SPECIAL = {"compare", "scan", "edit", "sign", "crop", "workflow"}


def open_with(app: AppTest, slug: str, uploads) -> AppTest:
    login(app)
    app.button(key=f"open_{slug}").click().run()
    files = [(name, data() if callable(data) else data, "application/octet-stream") for name, data in uploads]
    app.file_uploader[0].set_value(files if app.file_uploader[0].accept_multiple_files else files[0])
    return app.run()


def test_every_tool_has_a_flow():
    assert set(FLOWS) | SPECIAL == {t.slug for t in TOOLS}


@pytest.mark.parametrize("slug", FLOWS)
def test_upload_process_download(app, slug):
    if missing(BY_SLUG[slug].needs):
        pytest.skip("system binary not installed")
    uploads, fields, expected = FLOWS[slug]
    open_with(app, slug, uploads)
    for label, value in fields.items():
        next(t for t in [*app.text_input, *app.text_area] if t.label == label).input(value)
    app.button(key="process").click().run(timeout=180)
    assert not app.exception and not app.error, [e.value for e in app.error]
    result = app.session_state["work_result"]
    assert result.name == expected and result.data
    app.button(key="clear_all").click().run()
    assert "work_result" not in app.session_state


@pytest.mark.parametrize("data, message", [
    (b"hello", "not a valid PDF"),
    (b"%PDF-1.7 garbage", "damaged"),
    (protect(make_pdf(1), "pw"), "Use Unlock first"),
])
@pytest.mark.parametrize("slug", ["split", "rotate", "watermark", "merge"])
def test_bad_files_give_a_message(app, slug, data, message):
    uploads = [("a.pdf", data), ("b.pdf", data)] if slug == "merge" else [("a.pdf", data)]
    open_with(app, slug, uploads)
    assert not app.exception
    assert message in app.error[0].value


def result_of(app: AppTest):
    app.button(key="process").click().run(timeout=120)
    assert not app.exception and not app.error, [e.value for e in app.error]
    return app.session_state["work_result"]


def test_compare_page(app):
    login(app)
    app.button(key="open_compare").click().run()
    for uploader, data in zip(app.file_uploader, (make_pdf(2), make_pdf(3))):
        uploader.set_value(("a.pdf", data, "application/pdf"))
    app.run()
    assert result_of(app).name == "a_comparison.pdf"


def test_edit_page_adds_and_undoes_items(app):
    open_with(app, "edit", ONE)
    app.text_area[0].input("Hello").run()
    app.button(key="add_item").click().run()
    app.text_area[0].input("Second").run()
    app.button(key="add_item").click().run()
    app.button(key="undo_item").click().run()
    text = page_texts(result_of(app).data)[0]
    assert "Hello" in text and "Second" not in text


def test_sign_page(app):
    open_with(app, "sign", ONE)
    app.radio[0].set_value("Type").run()
    app.text_input[0].input("Ada L").run()
    assert "Ada L" in page_texts(result_of(app).data)[0]


def test_crop_page_with_margins(app):
    open_with(app, "crop", ONE)
    app.radio[0].set_value("Margins").run()
    assert result_of(app).name == "a_cropped.pdf"


def test_workflow_page(app):
    open_with(app, "workflow", ONE)
    app.multiselect[0].set_value(["Protect", "Rotate", "Page numbers"]).run()
    next(t for t in app.text_input if "Password" in t.label).input("pw").run()
    assert result_of(app).name == "a_workflow.pdf"


def test_several_files_come_back_as_a_zip(app):
    open_with(app, "rotate", [("a.pdf", make_pdf(1)), ("a.pdf", make_pdf(2))])
    result = result_of(app)
    assert result.name == "rotated_files.zip"
    assert zipfile.ZipFile(io.BytesIO(result.data)).namelist() == ["a_rotated.pdf", "2_a_rotated.pdf"]


def test_continue_to_another_tool_keeps_the_result(app):
    open_with(app, "rotate", ONE)
    result_of(app)
    app.button(key="next_page_numbers").click().run()
    assert result_of(app).name == "a_rotated_numbered.pdf"
    app.button(key="drop_handoff").click().run()
    assert app.file_uploader and "work_handoff" not in app.session_state


def test_shared_link_opens_the_tool():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.secrets["auth"] = {"username": "me", "password_hash": HASH}
    at.query_params["tool"] = "split"
    login(at.run())
    assert "<h1>Split PDF</h1>" in "".join(m.value for m in at.markdown)


def test_history_gets_the_job_but_never_the_file_name(app, monkeypatch):
    import activity
    sent = []
    monkeypatch.setattr(activity, "track", lambda *args: sent.append(args))
    open_with(app, "rotate", [("private-name.pdf", make_pdf(1))])
    assert sent[-1][3] is None
    result_of(app)
    done = sent[-1][3]
    assert done["tool"] == "rotate" and set(done) == {"id", "tool", "note"}
    assert "private-name" not in str(sent)


def test_compress_comes_first():
    assert TOOLS[0].slug == "compress"


def test_a_job_is_killed_when_the_user_leaves(monkeypatch, tmp_path):
    from utils import system

    class Leave(BaseException):
        """What Streamlit raises when another page was opened."""

    class State:
        def get(self, _):
            raise Leave

    monkeypatch.setattr(system.st, "session_state", State())
    start = time.monotonic()
    with pytest.raises(Leave):
        system.run(["sleep", "20"], tmp_path, 60)
    assert time.monotonic() - start < 3


def test_compress_shows_the_real_size_of_every_level(app, monkeypatch):
    from tools import compress
    calls = []

    def fake(data, preset, gray):
        calls.append((preset, gray))
        return data + b"\n" * {"Extreme": 10, "Recommended": 2000, "Low": 9000}[preset]

    monkeypatch.setattr(compress, "compress_preset", fake)
    monkeypatch.setattr("ui.missing", lambda needs: [])
    monkeypatch.setattr("utils.system.missing", lambda needs: [])
    login(app)
    app.button(key="open_compress").click().run()
    app.file_uploader[0].set_value([("a.pdf", make_pdf(1), "application/pdf")]).run()
    assert [p for p, _ in calls] == list(compress.PRESETS)
    assert len(app.session_state["work_levels"]) == 3
    app.radio[0].set_value("Low").run()
    result = result_of(app)
    assert len(result.data) == app.session_state["work_levels"][next(
        key for key in app.session_state["work_levels"] if key[1] == "Low")][0]
    assert len(calls) == 3  # the measured result was reused
    app.checkbox[0].check().run()
    assert len(calls) == 6 and app.radio[0].value == "Low"
