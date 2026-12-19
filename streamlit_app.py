"""Geospatial Applicant Screener - Streamlit entry point.

Run locally:   streamlit run streamlit_app.py
Deploy:        see docs/DEPLOYMENT.md (Streamlit Community Cloud, Hugging Face Spaces, Docker)
"""
import html

import streamlit as st

from streamlit_ui import accounts_ui, applicant, charts, criteria, state, store, theme, views
from streamlit_ui.auth import export_api_key, export_db_path, llm_ready

st.set_page_config(page_title="GeoScreen - Geospatial Applicant Screener", page_icon="🗺️", layout="wide", initial_sidebar_state="collapsed",
                   menu_items={"About": "Evidence-based screening of geospatial applications. A person makes every hiring decision."})
theme.inject_css()
export_api_key()
export_db_path()
user = accounts_ui.require_account()            # nothing below runs without a signed-in account
IS_EMPLOYER = user["role"] == "employer"
if IS_EMPLOYER:
    state.ensure_profile()

ACCOUNT = "🔒 Account"
if IS_EMPLOYER:
    PAGES = {
        "📊 Dashboard": views.dashboard_view,
        "🗂️ Pipeline": views.pipeline_view,
        "➕ Add applicants": views.add_view,
        "🎯 Job criteria": criteria.job_page,
        "❔ Help": views.help_view,
        ACCOUNT: lambda: accounts_ui.account_page(user),
    }
else:
    PAGES = {
        applicant.DASH: applicant.dashboard_view,
        applicant.CHECK: applicant.check_view,
        applicant.LEARN: applicant.learning_view,
        ACCOUNT: lambda: accounts_ui.account_page(user),
    }
HOME = next(iter(PAGES))

# programmatic navigation: applied before the nav widget is created
if "_goto" in st.session_state:
    st.session_state["nav"] = st.session_state.pop("_goto")
if st.session_state.get("nav") not in PAGES:
    st.session_state["nav"] = HOME

LOGO = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.6" fill="#fff"/></svg>')
with st.container(key="topbar"):
    brand, nav, actions = st.columns([1.7, 6.3, 3.4], vertical_alignment="center")
    brand.html(f'<div class="gs-brand"><div class="gs-logo">{charts.svg_to_img(LOGO)}</div><div><b>Geo<span>Screen</span></b><small>Geospatial applicant screener</small></div></div>')
    with nav:
        st.radio("Navigate", list(PAGES), horizontal=True, key="nav", label_visibility="collapsed")
    with actions:
        if IS_EMPLOYER:
            a1, a2, a3 = st.columns([1.05, 1.25, 1.1])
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
            who = a3.popover(f"👤 {user['name'].split()[0][:10]}", width="stretch")
        else:
            who = st.popover(f"👤 {user['name'].split()[0][:14]}", width="stretch")
        with who:
            st.caption(f"{user['email']} · {'Employer' if IS_EMPLOYER else 'Job seeker'}")
            if st.button("Sign out", width="stretch", key="signout"):
                accounts_ui.sign_out("You have been signed out.")
                st.rerun()

for note in st.session_state.pop("_notices", []):
    st.warning(note)

PAGES[st.session_state["nav"]]()

st.html(f'<div class="gs-sub" style="text-align:center;margin-top:2.5rem">Screening aid only — a person makes every hiring decision · '
        f'Claude review: {"available" if llm_ready() else "off"} · {('Criteria: ' + html.escape(state.rubric()['job']['title'])) if IS_EMPLOYER else 'Your files are never stored'}</div>')
