"""Session state helpers: the active scoring criteria (profile + compiled rubric)."""
from __future__ import annotations

import copy

import streamlit as st
import yaml

from .auth import get_secret

from geospatial_screener.config import list_profiles, load_library, rubric_from_profile

DEFAULT_PRESET = "gis_analyst"


@st.cache_resource(show_spinner=False)
def library() -> dict:
    return load_library()


@st.cache_resource(show_spinner=False)
def presets() -> list[dict]:
    return list_profiles()


def preset_profile(preset_id: str) -> dict:
    p = next(x for x in presets() if x["id"] == preset_id)
    return yaml.safe_load(p["path"].read_text(encoding="utf-8"))


def set_profile(profile: dict, source: str) -> None:
    """Compile and activate a profile. Raises ValueError with a readable message if it is invalid."""
    rubric = rubric_from_profile(copy.deepcopy(profile), library(), source=source)
    st.session_state["profile"] = copy.deepcopy(profile)
    st.session_state["rubric"] = rubric
    st.session_state["criteria_source"] = source
    # results computed under older criteria are no longer comparable
    for k in ("last_result", "batch"):
        st.session_state.pop(k, None)


def ensure_profile() -> None:
    if "rubric" not in st.session_state:
        set_profile(preset_profile(DEFAULT_PRESET), f"Role preset: {preset_profile(DEFAULT_PRESET)['job']['title']}")


def rubric():
    ensure_profile()
    return st.session_state["rubric"]


def profile() -> dict:
    ensure_profile()
    return st.session_state["profile"]


def password_is_set() -> bool:
    return bool(get_secret("APP_PASSWORD"))
