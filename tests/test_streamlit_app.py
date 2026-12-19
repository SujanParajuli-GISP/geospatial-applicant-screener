"""Headless tests of the Streamlit app using Streamlit's AppTest harness."""
import io
import zipfile

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from geospatial_screener.config import DEFAULT_PROFILE, load_rubric  # noqa: E402
from geospatial_screener.single import UploadedFile, evaluate_files  # noqa: E402
from tests.conftest import ROOT  # noqa: E402

APP = str(ROOT / "streamlit_app.py")
DASH, PIPE, ADD, CRIT, HELP, ACC = "📊 Dashboard", "🗂️ Pipeline", "➕ Add applicants", "🎯 Job criteria", "❔ Help", "🔒 Account"


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("SCREENER_DB", str(tmp_path / "accounts.db"))


def make_user(role="employer", email=None):
    from geospatial_screener import accounts
    user, _ = accounts.register(email or f"{role}@example.com", "Correct-horse-9", "Test Person", role,
                                organization="Acme Geo" if role == "employer" else "", consent=True)
    return user


def new_app(role="employer") -> AppTest:
    import time
    at = AppTest.from_file(APP, default_timeout=120)
    at.session_state["user"] = make_user(role)
    at.session_state["_seen"] = time.time()
    return at


def html_of(at) -> str:
    return " ".join(e.proto.body for e in at.get("html"))


def applicant(sample="sample_applications/Priya_Raman_Resume.txt", name_cover=None, uid="u1") -> dict:
    p = ROOT / "examples" / sample
    out = evaluate_files(load_rubric(DEFAULT_PROFILE), [UploadedFile(p.name, p.read_bytes(), "resume")])
    d = out.data["decision"]
    return {"uid": uid, "name": out.name, "score": d["score"], "decision": d["key"], "recommendation": d["recommendation"],
            "data": out.data, "md": out.report_md, "source": "single", "added": "now"}


def test_every_page_renders_without_errors(monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = new_app().run()
    assert not at.exception
    for page in (PIPE, ADD, CRIT, HELP, ACC, DASH):
        at.radio(key="nav").set_value(page).run()
        assert not at.exception, page


def test_empty_dashboard_offers_next_steps_and_samples(monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = new_app().run()
    page = html_of(at)
    assert "Screen smarter" in page and "Set the job criteria" in page
    assert any(b.label.endswith("Load sample applicants") for b in at.button)


def test_sample_data_fills_the_dashboard(monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = new_app().run()
    next(b for b in at.button if b.label.endswith("Load sample applicants")).click().run()
    assert not at.exception
    page = html_of(at)
    assert "Hiring dashboard" in page and "Score distribution" in page and "Top applicants" in page
    assert "Priya Raman" in page
    assert "Needs attention" in page and "Active criteria" in page


def test_pipeline_board_groups_applicants_by_decision(monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = new_app().run()
    at.session_state["applicants"] = [applicant("sample_applications/Priya_Raman_Resume.txt", uid="a"),
                                      applicant("sample_applications/Elena_Voss_Resume.txt", uid="b")]
    at.radio(key="nav").set_value(PIPE).run()
    assert not at.exception
    page = html_of(at)
    assert "Moves forward" in page and "Needs review" in page and "Does not move forward" in page
    assert "Priya Raman" in page and "Elena Voss" in page


def test_detail_view_shows_score_decision_and_every_metric(monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = new_app().run()
    at.session_state["applicants"] = [applicant()]
    at.session_state["selected"] = "u1"
    at.radio(key="nav").set_value(PIPE).run()
    assert not at.exception
    page = html_of(at)
    for must in ("MOVES FORWARD", "Skill profile", "Scores by area", "Why this decision", "Strengths", "interview questions"):
        assert must in page, must
    assert "data:image/svg+xml;base64" in page          # score ring and radar are present
    labels = [t.label for t in at.tabs]
    assert labels == ["Overview", "Score breakdown", "Evidence", "Documents & checks", "Report"]
    assert any("ArcGIS Enterprise deployment" in html_of(at) for _ in [0])       # quoted evidence in the Evidence tab


def test_job_description_analysis_flow(monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = new_app().run()
    at.radio(key="nav").set_value(CRIT).run()
    at.radio(key="criteria_mode").set_value("From a job description / SOW").run()
    jd = (ROOT / "examples" / "job_descriptions" / "uav_survey_technician.txt").read_text(encoding="utf-8")
    at.text_area(key="jd_text").set_value(jd).run()
    next(b for b in at.button if b.label == "Analyze job description").click().run()
    assert not at.exception
    assert any("Detected role" in s.value for s in at.success)
    assert "UAV Mapping and Survey Technician" in " ".join(s.value for s in at.success)


def test_short_job_description_gives_a_friendly_error(monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    at = new_app().run()
    at.radio(key="nav").set_value(CRIT).run()
    at.radio(key="criteria_mode").set_value("From a job description / SOW").run()
    at.text_area(key="jd_text").set_value("too short").run()
    next(b for b in at.button if b.label == "Analyze job description").click().run()
    assert any("too short" in e.value for e in at.error)


def test_exports_contain_the_ranked_applicants():
    def script():
        import streamlit as st
        from streamlit_ui import store
        st.session_state["csv"] = store.csv_bytes()
        st.session_state["xlsx"] = store.excel_bytes()
        st.session_state["zip"] = store.reports_zip()
        st.session_state["counts"] = store.counts()

    at = AppTest.from_function(script, default_timeout=60)
    at.session_state["applicants"] = [applicant("sample_applications/Elena_Voss_Resume.txt", uid="b"),
                                      applicant("sample_applications/Priya_Raman_Resume.txt", uid="a")]
    at.run()
    assert not at.exception
    csv_text = at.session_state["csv"].decode("utf-8-sig")
    assert csv_text.index("Priya Raman") < csv_text.index("Elena Voss")                 # ranked by score
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(at.session_state["xlsx"]))
    assert wb.sheetnames == ["Ranked", "Needs Review"] and wb["Ranked"].max_row == 3
    names = zipfile.ZipFile(io.BytesIO(at.session_state["zip"])).namelist()
    assert len(names) == 2 and names[0].startswith("001_Priya")
    c = at.session_state["counts"]
    assert (c["total"], c["advance"], c["decline"]) == (2, 1, 1)


def test_nothing_is_shown_without_an_account():
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    assert "nav" not in [r.key for r in at.radio]       # no navigation, no data
    assert [t.label for t in at.tabs][:3] == ["Sign in", "Create account", "Forgot password"]


def test_sign_in_flow_and_wrong_password():
    from geospatial_screener import accounts
    accounts.register("pat@example.com", "Correct-horse-9", "Pat Lee", "employer", organization="Acme", consent=True)
    at = AppTest.from_file(APP, default_timeout=120).run()
    form = at.tabs[0]
    form.text_input[0].set_value("pat@example.com")
    form.text_input[1].set_value("wrong-password-1")
    form.button[0].click().run()
    assert any("incorrect" in e.value for e in at.error) and "nav" not in [r.key for r in at.radio]
    at.tabs[0].text_input[0].set_value("pat@example.com")
    at.tabs[0].text_input[1].set_value("Correct-horse-9")
    at.tabs[0].button[0].click().run()
    assert "nav" in [r.key for r in at.radio] and not at.exception


def test_applicant_sees_job_seeker_pages_only():
    at = new_app("applicant").run()
    assert not at.exception
    opts = list(at.radio(key="nav").options)
    assert opts == ["🏠 My dashboard", "📄 Check my resume", "📚 Learning plan", ACC]
    for page in opts:
        at.radio(key="nav").set_value(page).run()
        assert not at.exception, page
    assert "Pipeline" not in " ".join(opts)


def test_applicant_resume_check_gives_score_gaps_and_learning_links():
    at = new_app("applicant").run()
    at.radio(key="nav").set_value("📄 Check my resume").run()
    assert not at.exception
    sample = ROOT / "examples" / "sample_applications" / "Elena_Voss_Resume.txt"
    from streamlit_ui import applicant
    from geospatial_screener import learning as L
    from geospatial_screener.config import load_rubric, DEFAULT_PROFILE
    out = evaluate_files(load_rubric(DEFAULT_PROFILE), [UploadedFile(sample.name, sample.read_bytes(), "resume")])
    gaps = L.gap_report(out.data)
    res = {"role_title": "GIS Analyst", "profile_id": "gis_analyst", "score": out.data["decision"]["score"],
           "standing": L.standing(out.data["decision"]["score"], out.data["thresholds"]), "gaps": gaps,
           "tips": L.resume_tips(out.data), "data": out.data, "saved": False}
    at.session_state["app_result"] = res
    at.run()
    assert not at.exception
    page = html_of(at)
    assert "Scores by skill area" in page and "data:image/svg+xml;base64" in page
    assert [t.label for t in at.tabs][-3:] == ["Where you stand", "Improve your resume", "Learning plan"]
    assert [c for c in at.checkbox if c.key and c.key.startswith("done_chk")]       # tick-off boxes for the plan items


def test_applicant_can_save_scores_and_delete_account():
    from geospatial_screener import accounts
    at = new_app("applicant").run()
    uid = at.session_state["user"]["id"]
    accounts.save_assessment(uid, "GIS Analyst", 61.0, "possible", [{"key": "spatial_coding", "label": "Coding", "weight": 30, "pct": 40, "missing": ["sql"]}])
    at.radio(key="nav").set_value("📚 Learning plan").run()
    assert not at.exception and "Based on your check" in " ".join(c.value for c in at.caption)
    assert accounts.list_assessments(uid)[0]["score"] == 61.0


def test_employer_cannot_reach_applicant_pages():
    at = new_app("employer").run()
    assert "📄 Check my resume" not in list(at.radio(key="nav").options)


def test_blind_bulk_import_hides_names_everywhere():
    def script():
        import json
        import streamlit as st
        from pathlib import Path
        from streamlit_ui import state, store, views
        state.ensure_profile()
        views._run_bulk(Path(st.query_params.get("dir", "")), True, False, 0)
        st.session_state["dump"] = json.dumps([[a["name"], a["data"], a["md"]] for a in store.all_applicants()])

    at = AppTest.from_function(script, default_timeout=120)
    at.query_params["dir"] = str(ROOT / "examples" / "sample_applications")
    at.run()
    assert not at.exception
    dump = at.session_state["dump"]
    for real in ("Priya", "Raman", "Tomas", "Elena Voss"):
        assert real not in dump, real
    assert "C-0001" in dump
