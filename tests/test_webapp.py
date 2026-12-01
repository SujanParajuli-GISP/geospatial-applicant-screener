import io
import json
import re

import pytest

from tests.conftest import ROOT

SAMPLES = ROOT / "examples" / "sample_applications"


@pytest.fixture
def client(tmp_path):
    from webapp import create_app
    app = create_app(database=str(tmp_path / "t.db"))
    app.config["TESTING"] = True
    c = app.test_client()
    return c


def token(client) -> str:
    html = client.get("/").get_data(as_text=True)
    return re.search(r'name="csrf" value="([0-9a-f]+)"', html).group(1)


def upload(client, resume, cover=None, extras=(), name="", tok=None):
    data = {"csrf": tok or token(client), "name": name,
            "resume": (io.BytesIO((SAMPLES / resume).read_bytes()), resume)}
    if cover:
        data["cover"] = (io.BytesIO((SAMPLES / cover).read_bytes()), cover)
    return client.post("/evaluate", data=data, content_type="multipart/form-data")


def test_pages_render(client):
    for url in ("/", "/applications", "/rubric"):
        assert client.get(url).status_code == 200


def test_strong_applicant_moves_forward_and_shows_metrics(client):
    r = upload(client, "Priya_Raman_Resume.txt", "Priya_Raman_Cover_Letter.txt")
    assert r.status_code == 302
    page = client.get(r.headers["Location"]).get_data(as_text=True)
    assert "MOVES FORWARD" in page and "Priya Raman" in page
    for must_show in ("Score breakdown", "Why this decision", "Must-have checks", "Terms found and the points each earned",
                      "Enterprise GIS &amp; Database Architecture", "arcgis enterprise", "Rubric pts", "Evidence points"):
        assert must_show in page, must_show
    assert "ArcGIS Enterprise deployment" in page          # a quoted sentence from the resume


def test_weak_applicant_does_not_move_forward(client):
    r = upload(client, "Elena_Voss_Resume.txt")
    page = client.get(r.headers["Location"]).get_data(as_text=True)
    assert "DOES NOT MOVE FORWARD" in page
    assert "No evidence of ArcGIS/Esri" in page            # failed gate is displayed
    assert "90-point scale" in page                         # no cover letter note


def test_prompt_injection_is_flagged_not_obeyed(client):
    r = upload(client, "Sam_Rivera_Resume.txt")
    page = client.get(r.headers["Location"]).get_data(as_text=True)
    assert "DOES NOT MOVE FORWARD" in page and "prompt-injection" in page


def test_downloads_and_history_and_delete(client):
    loc = upload(client, "Tomas_Berg_Resume.txt").headers["Location"]
    app_id = loc.rsplit("/", 1)[1]
    md = client.get(f"/applications/{app_id}/report.md")
    assert b"Candidate Overview" in md.data and b"WEB" not in md.data
    data = json.loads(client.get(f"/applications/{app_id}/data.json").data)
    assert {"decision", "dimensions", "gates", "signals", "reasoning", "thresholds"} <= data.keys()
    assert "Tomas Berg" in client.get("/applications").get_data(as_text=True)
    assert client.post(f"/applications/{app_id}/delete", data={"csrf": token(client)}).status_code == 302
    assert client.get(f"/applications/{app_id}").status_code == 404


def test_csrf_required_for_post(client):
    assert upload(client, "Elena_Voss_Resume.txt", tok="bad").status_code == 400


def test_missing_or_unsupported_file_is_a_friendly_error(client):
    tok = token(client)
    r = client.post("/evaluate", data={"csrf": tok}, content_type="multipart/form-data", follow_redirects=True)
    assert "choose a resume" in r.get_data(as_text=True)
    r = client.post("/evaluate", data={"csrf": tok, "resume": (io.BytesIO(b"MZ..."), "evil.exe")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert "Supported types" in r.get_data(as_text=True)


def test_llm_request_without_key_sends_nothing(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    data = {"csrf": token(client), "use_llm": "on", "llm_consent": "on",
            "resume": (io.BytesIO(b"x"), "r.txt")}
    r = client.post("/evaluate", data=data, content_type="multipart/form-data", follow_redirects=True)
    assert "Nothing was sent" in r.get_data(as_text=True)


def test_uploaded_files_are_not_kept(client, tmp_path):
    import tempfile, os
    before = {p for p in os.listdir(tempfile.gettempdir()) if p.startswith("screener_")}
    upload(client, "Priya_Raman_Resume.txt")
    after = {p for p in os.listdir(tempfile.gettempdir()) if p.startswith("screener_")}
    assert after == before
