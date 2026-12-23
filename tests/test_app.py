"""Login rules and every page, driven through Streamlit's own test runner."""
import re
import time

import bcrypt
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import auth
from tests.conftest import make_image, make_pdf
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
    assert app.title[0].value == tool.name
    assert not app.exception and not app.error


def _office_file() -> bytes:
    from tools.pdf_to_word import to_docx
    return to_docx(make_pdf(1))


# slug -> (uploads, text fields to fill, expected output name)
FLOWS = {
    "compress": ([("a.pdf", make_pdf(2))], {}, "a_compressed.pdf"),
    "ocr": ([("a.pdf", make_pdf(1))], {}, "a_ocr.pdf"),
    "repair": ([("a.pdf", make_pdf(2)[:-40])], {}, "a_repaired.pdf"),
    "merge": ([("a.pdf", make_pdf(1)), ("b.pdf", make_pdf(2))], {}, "a_merged.pdf"),
    "split": ([("a.pdf", make_pdf(3))], {"Page ranges": "1,2-3"}, "a_split.zip"),
    "organize": ([("a.pdf", make_pdf(3))], {}, "a_organized.pdf"),
    "rotate": ([("a.pdf", make_pdf(1))], {}, "a_rotated.pdf"),
    "pdf_to_image": ([("a.pdf", make_pdf(2))], {}, "a_jpg.zip"),
    "image_to_pdf": ([("a.jpg", make_image())], {}, "a.pdf"),
    "pdf_to_word": ([("a.pdf", make_pdf(1))], {}, "a.docx"),
    "office_to_pdf": ([("a.docx", _office_file)], {}, "a.pdf"),
    "extract": ([("a.pdf", make_pdf(1))], {}, "a_text.txt"),
    "page_numbers": ([("a.pdf", make_pdf(2))], {}, "a_numbered.pdf"),
    "watermark": ([("a.pdf", make_pdf(2))], {}, "a_watermarked.pdf"),
    "metadata": ([("a.pdf", make_pdf(1))], {"Title": "New"}, "a_metadata.pdf"),
    "protect": ([("a.pdf", make_pdf(1))], {"Password": "pw", "Repeat password": "pw"}, "a_protected.pdf"),
    "unlock": ([("a.pdf", protect(make_pdf(1), "pw"))], {"Password of this PDF": "pw"}, "a_unlocked.pdf"),
}


def open_with(app: AppTest, slug: str, uploads) -> AppTest:
    login(app)
    app.button(key=f"open_{slug}").click().run()
    files = [(name, data() if callable(data) else data, "application/octet-stream") for name, data in uploads]
    app.file_uploader[0].set_value(files if app.file_uploader[0].accept_multiple_files else files[0])
    return app.run()


def test_every_tool_has_a_flow():
    assert set(FLOWS) == {t.slug for t in TOOLS}


@pytest.mark.parametrize("slug", FLOWS)
def test_upload_process_download(app, slug):
    if missing(BY_SLUG[slug].needs):
        pytest.skip("system binary not installed")
    uploads, fields, expected = FLOWS[slug]
    open_with(app, slug, uploads)
    for label, value in fields.items():
        next(t for t in app.text_input if t.label == label).input(value)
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
