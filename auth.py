"""Single-user login: bcrypt check, lockout, inactivity timeout, logout."""
from __future__ import annotations

import hmac
import time

import bcrypt
import streamlit as st

from utils.state import clear_files

# False = anyone with the link can use the tools. Set to True to bring the login back;
# it then needs the [auth] secrets described in README.md.
REQUIRE_LOGIN = False

IDLE_SECONDS = 30 * 60
MAX_FAILS = 5
LOCK_SECONDS = 15 * 60


@st.cache_resource
def _attempts() -> dict[str, float]:
    """Failed-login counter shared by all sessions, so a page refresh can't reset it."""
    # ponytail: in-memory, resets when the app restarts. Persist it if that ever matters.
    return {"fails": 0, "locked_until": 0.0}


def _credentials() -> tuple[tuple[str, bytes] | None, str]:
    """((username, bcrypt hash), "") from st.secrets, or (None, what is wrong with them).

    The explanation never contains a value from the secrets.
    """
    try:
        names = list(st.secrets)
    except Exception as exc:
        # Streamlit raises the same error type for "no file" and "cannot be parsed".
        if "pars" in str(exc).lower():
            return None, (
                "The secrets are not valid TOML. Both values need straight double quotes, "
                "and each entry must be on its own line."
            )
        return None, "No secrets were found. The Secrets box is empty or was not saved."
    if "auth" not in names:
        return None, "The secrets were found, but the first line `[auth]` is missing."
    cfg = st.secrets["auth"]
    for name in ("username", "password_hash"):
        if not hasattr(cfg, "keys") or not str(cfg.get(name, "")).strip():
            return None, f"`{name}` is missing or empty under `[auth]`."
    username, hashed = str(cfg["username"]).strip(), str(cfg["password_hash"]).strip().encode()
    try:
        bcrypt.checkpw(b"probe", hashed)
    except ValueError:
        return None, (
            "`password_hash` is not a real bcrypt hash. It must be the full 60-character text "
            "starting with `$2b$` that the script printed, not your password or the example."
        )
    return (username, hashed), ""


def _matches(username: str, password: str, expected: tuple[str, bytes]) -> bool:
    """Check both values without revealing through timing which one was wrong."""
    user_ok = hmac.compare_digest(username.strip().encode(), expected[0].encode())
    try:
        password_ok = bcrypt.checkpw(password.encode(), expected[1])
    except ValueError:  # over bcrypt's 72-byte limit
        password_ok = False
    return user_ok and password_ok


def touch() -> None:
    """Record activity."""
    st.session_state["last_seen"] = time.time()


def _expired() -> bool:
    return time.time() - st.session_state.get("last_seen", 0) > IDLE_SECONDS


def logout(message: str = "You are logged out.") -> None:
    """Wipe all files and the login from this session."""
    clear_files()
    st.session_state.clear()
    st.session_state["login_message"] = message


@st.fragment(run_every=60)
def watch_idle() -> None:
    """Log out an idle tab by itself. Its own ticks do not count as activity."""
    if _expired():
        logout("You were logged out after 30 minutes of inactivity.")
        st.rerun()


def require_login() -> None:
    """Stop the script here unless the user is logged in (or the login is switched off)."""
    if not REQUIRE_LOGIN:
        touch()  # idle tabs are still wiped by watch_idle()
        return
    if st.session_state.get("user"):
        if not _expired():
            touch()
            return
        logout("You were logged out after 30 minutes of inactivity.")
    _login_page()
    st.stop()


def _login_page() -> None:
    with st.container(key="login"):
        st.title("PDF Toolkit", anchor=False)
        if message := st.session_state.pop("login_message", None):
            st.info(message)
        expected, problem = _credentials()
        if expected is None:
            st.error(
                f"Login is not set up. {problem}\n\nRun `python scripts/hash_password.py` and add its "
                "output to `.streamlit/secrets.toml` or to Settings > Secrets on Streamlit Cloud."
            )
            return
        with st.form("login_form", border=False):
            username = st.text_input("Username", autocomplete="username")
            password = st.text_input(
                "Password", type="password", autocomplete="current-password"
            )
            submitted = st.form_submit_button("Log in", type="primary", width="stretch")
        if submitted:
            _try_login(username, password, expected)


def _try_login(username: str, password: str, expected: tuple[str, bytes]) -> None:
    state = _attempts()
    wait = state["locked_until"] - time.time()
    if wait > 0:
        st.error(f"Too many failed attempts. Try again in {int(wait // 60) + 1} minute(s).")
        return
    if _matches(username, password, expected):
        state.update(fails=0, locked_until=0.0)
        st.session_state.clear()
        st.session_state["user"] = expected[0]
        touch()
        st.rerun()
    state["fails"] += 1
    if state["fails"] >= MAX_FAILS:
        state.update(fails=0, locked_until=time.time() + LOCK_SECONDS)
        st.error(f"Too many failed attempts. Login is locked for {LOCK_SECONDS // 60} minutes.")
    else:
        st.error(f"Wrong username or password. {int(MAX_FAILS - state['fails'])} attempt(s) left.")
