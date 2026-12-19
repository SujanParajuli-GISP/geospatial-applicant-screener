"""Secrets and configuration helpers for the hosted app.

Accounts, sign-in and the UI for them live in accounts_ui.py (storage and rules in geospatial_screener/accounts.py).

Optional settings (Streamlit Secrets or environment variables):
  ANTHROPIC_API_KEY      enables the optional Claude review
  EMPLOYER_INVITE_CODE   when set, employer registration requires this code (keeps competitors/spammers out of hiring workspaces)
  ALLOW_SIGNUPS          "false" closes registration (existing users can still sign in)
  SESSION_IDLE_MINUTES   idle sign-out, default 30
  SCREENER_DB            path of the SQLite accounts database, default data/accounts.db
"""
from __future__ import annotations

import os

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


def export_db_path() -> None:
    path = get_secret("SCREENER_DB")
    if path:
        os.environ["SCREENER_DB"] = path


def llm_ready() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def signups_open() -> bool:
    return (get_secret("ALLOW_SIGNUPS", "true") or "true").strip().lower() not in ("false", "0", "no", "off")


def employer_invite_code() -> str | None:
    return get_secret("EMPLOYER_INVITE_CODE") or None


def idle_minutes() -> int:
    try:
        return max(5, int(get_secret("SESSION_IDLE_MINUTES", "30") or 30))
    except ValueError:
        return 30
