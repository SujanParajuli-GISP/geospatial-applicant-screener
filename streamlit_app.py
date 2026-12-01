"""Geospatial Applicant Screener - Streamlit entry point.

Run locally:   streamlit run streamlit_app.py
Deploy:        see docs/DEPLOYMENT.md (Streamlit Community Cloud, Hugging Face Spaces, Docker)
"""
import html

import streamlit as st

from streamlit_ui import charts, criteria, state, store, theme, views
from streamlit_ui.auth import export_api_key, llm_ready, require_login

st.set_page_config(page_title="Geospatial Applicant Screener", page_icon="🗺️", layout="wide", initial_sidebar_state="collapsed",
                   menu_items={"About": "Evidence-based screening of geospatial applications. A person makes every hiring decision."})
theme.inject_css()
export_api_key()
require_login()
state.ensure_profile()

PAGES = {
    "📊 Dashboard": views.dashboard_view,
    "🗂️ Pipeline": views.pipeline_view,
    "➕ Add applicants": views.add_view,
    "🎯 Job criteria": criteria.job_page,
    "❔ Help": views.help_view,
}

# programmatic navigation: applied before the nav widget is created
if "_goto" in st.session_state:
    st.session_state["nav"] = st.session_state.pop("_goto")
if st.session_state.get("nav") not in PAGES:
    st.session_state["nav"] = "📊 Dashboard"

LOGO = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.6" fill="#fff"/></svg>')
brand, nav, actions = st.columns([2.1, 6.3, 2.2], vertical_alignment="center")
brand.html(f'<div class="gs-brand"><div class="gs-logo">{charts.svg_to_img(LOGO)}</div><div><b>GeoScreen</b><small>Geospatial applicant screener</small></div></div>')
with nav:
    st.radio("Navigate", list(PAGES), horizontal=True, key="nav", label_visibility="collapsed")
with actions:
    a1, a2 = st.columns(2)
    if a1.button("＋ Add", type="primary", width="stretch"):
        views.goto("➕ Add applicants")
    with a2.popover("⬇ Export", width="stretch"):
        n = store.counts()["total"]
        if n:
            st.download_button("Excel (.xlsx)", store.excel_bytes(), "shortlist.xlsx", width="stretch",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            st.download_button("CSV", store.csv_bytes(), "shortlist.csv", mime="text/csv", width="stretch")
            st.download_button("Reports (.zip of .md)", store.reports_zip(), "reports.zip", mime="application/zip", width="stretch")
            if st.button("Clear all applicants", width="stretch"):
                store.clear()
                st.rerun()
        else:
            st.caption("Nothing to export yet.")

if not state.password_is_set():
    st.html('<div style="background:#fff3dc;border:1px solid #f5d9a0;color:#8a5a00;border-radius:12px;padding:.45rem .9rem;font-size:.82rem;font-weight:700;margin:.2rem 0 .6rem">'
            '⚠️ No access password is set — anyone with this app\'s link can use it. Add <code>APP_PASSWORD</code> to Secrets before sharing or uploading real applicants.</div>')
for note in st.session_state.pop("_notices", []):
    st.warning(note)

PAGES[st.session_state["nav"]]()

st.html(f'<div class="gs-sub" style="text-align:center;margin-top:2.5rem">Screening aid only — a person makes every hiring decision · '
        f'Claude review: {"available" if llm_ready() else "off"} · Criteria: {html.escape(state.rubric()["job"]["title"])}</div>')
