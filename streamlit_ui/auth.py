"""Access control and secret handling for the hosted app.

A public Streamlit URL is reachable by anyone. This app handles applicant data, so set APP_PASSWORD in the
app's Secrets (Streamlit Community Cloud) or as an environment variable; the app then asks for it before
showing anything. Prefer ALSO restricting who can view the app in the platform's sharing settings.
"""
from __future__ import annotations

import hmac
import os
import time

import streamlit as st


def get_secret(name: str, default: str | None = None) -> str | None:
    """Streamlit secrets first (Cloud), then environment variables (Docker / local)."""
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:                       # no secrets file configured
        pass
    return os.environ.get(name, default)


def export_api_key() -> None:
    """Make the Anthropic key from Secrets visible to the SDK (it reads the environment)."""
    key = get_secret("ANTHROPIC_API_KEY")
    if key:
        os.environ["ANTHROPIC_API_KEY"] = key


def llm_ready() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


MAX_FAILS = 5


def require_login() -> None:
    """Block the app behind APP_PASSWORD when one is configured; warn loudly when it is not."""
    password = get_secret("APP_PASSWORD")
    if not password:
        return                  # a warning banner is shown in the top bar (streamlit_app.py)
    if st.session_state.get("authed"):
        return
    st.title("🗺️ Geospatial Applicant Screener")
    st.write("This application is protected. Enter the access password to continue.")
    if st.session_state.get("fails", 0) >= MAX_FAILS:
        st.error("Too many incorrect attempts in this session. Reload the page to try again.")
        st.stop()
    with st.form("login"):
        entered = st.text_input("Password", type="password")
        ok = st.form_submit_button("Sign in")
    if ok:
        if hmac.compare_digest(entered.encode(), password.encode()):
            st.session_state["authed"] = True
            st.rerun()
        st.session_state["fails"] = st.session_state.get("fails", 0) + 1
        time.sleep(1)                       # slow down guessing
        st.error("Incorrect password.")
    st.stop()
