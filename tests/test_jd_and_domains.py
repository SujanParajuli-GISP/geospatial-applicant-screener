from pathlib import Path

import pytest

from geospatial_screener.config import list_profiles, load_rubric, rubric_from_profile
from geospatial_screener.jd_profile import analyze_job_text, build_profile, extract_title, suggest_custom_terms
from geospatial_screener.pipeline import Options, run
from geospatial_screener.scoring import evaluate_rules
from tests.conftest import ROOT, make_candidate, make_doc

JDS = ROOT / "examples" / "job_descriptions"
CROSS = ROOT / "examples" / "cross_domain"


def jd(name: str) -> str:
    return (JDS / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("file,top_area,gate", [
    ("remote_sensing_analyst.txt", "remote_sensing", "remote_sensing_tools"),
    ("web_gis_developer.txt", "web_gis_development", "software_development"),
    ("uav_survey_technician.txt", "photogrammetry_uav", "survey_mapping_tools"),
    ("flood_risk_gis_analyst.txt", "domain_water_hydrology", "gis_software"),
])
def test_builder_finds_the_core_area_and_gate(file, top_area, gate):
    profile, analysis = build_profile(jd(file))
    ids = [a["id"] for a in profile["areas"]]
    assert ids[0] == top_area or top_area in ids[:2]
    assert gate in profile["gates"]
    assert sum(a["weight"] for a in profile["areas"]) == 100
    assert all(isinstance(a["weight"], int) for a in profile["areas"])
    rubric_from_profile(profile)                       # must compile


def test_required_text_counts_more_than_preferred():
    text = ("Remote Sensing Analyst\n\nRequired qualifications\n- Experience with ENVI and image classification of satellite imagery.\n\n"
            "Preferred\n- Experience with lidar, terrain models and photogrammetry software such as Pix4D and Metashape.\n"
            "- Familiarity with drone mapping, ortho mosaics and point clouds.\n")
    scores = {a.id: a.score for a in analyze_job_text(text)}
    assert scores["remote_sensing"] > scores["photogrammetry_uav"]


def test_title_and_years_extraction():
    assert extract_title("Flood Risk GIS Analyst - Riverside County Water Agency\nBlah") == "Flood Risk GIS Analyst"
    assert extract_title("Job Title: Senior Cartographer\nmore") == "Senior Cartographer"
    _, a = build_profile(jd("web_gis_developer.txt"))
    assert a["years"] == 5


def test_too_short_or_non_geospatial_text_is_rejected():
    with pytest.raises(ValueError):
        build_profile("Hire a nice person.")
    with pytest.raises(ValueError):
        build_profile("We are looking for an experienced barista to craft coffee drinks, manage the espresso machine, "
                      "keep the counter clean and greet customers warmly every morning of the week.")


def test_custom_keywords_become_a_scored_area():
    profile, _ = build_profile(jd("remote_sensing_analyst.txt"), custom_keywords=["Bentley Map", "SmallWorld"], custom_weight=15)
    r = rubric_from_profile(profile)
    custom = next(d for d in r.dimensions if d.key == "jd_requirements")
    assert custom.weight == 15
    with_kw = make_candidate([make_doc("r.txt", "Maintained utility data in SmallWorld and Bentley Map for the electric network team daily.", "resume")])
    without = make_candidate([make_doc("r.txt", "Maintained customer records for the sales team daily.", "resume")])
    assert evaluate_rules(with_kw, r).dim("jd_requirements").raw > evaluate_rules(without, r).dim("jd_requirements").raw


def test_employer_name_is_ignored_when_given():
    profile, _ = build_profile(jd("remote_sensing_analyst.txt"), organization="Meridian Earth Observation Group")
    r = rubric_from_profile(profile)
    cover = make_candidate([make_doc("c.txt", "Dear Hiring Manager, I am excited to apply to Meridian Earth Observation Group. Sincerely, X", "cover_letter")])
    assert evaluate_rules(cover, r).dim("remote_sensing").raw == 1.0


def test_suggested_terms_ignore_library_vocabulary():
    s = suggest_custom_terms("We use Bentley OpenUtilities and ArcGIS Pro with Python and the HEC-RAS model.\nExperience with Hexagon GeoMedia required.")
    assert any("GeoMedia" in t for t in s)
    assert not any(t in ("ArcGIS", "Python", "HEC", "RAS") for t in s)


def test_each_cross_domain_applicant_scores_best_under_their_own_role():
    want = {"Lena_Okafor": "remote_sensing_analyst", "Diego_Marin": "gis_developer", "Rhea_Patel": "surveyor_photogrammetrist",
            "Noor_Haddad": "cartographer", "Owen_Brooks": "geospatial_data_scientist"}
    rubrics = {p["id"]: load_rubric(p["path"]) for p in list_profiles() if p["id"] in set(want.values()) | {"gis_analyst"}}
    for stem, own in want.items():
        text = (CROSS / f"{stem}_Resume.txt").read_text(encoding="utf-8")
        scores = {pid: evaluate_rules(make_candidate([make_doc(f"{stem}.txt", text, "resume")]), r).total for pid, r in rubrics.items()}
        assert max(scores, key=scores.get) == own, (stem, scores)
        assert scores[own] >= 70, (stem, scores[own])        # a strong specialist reaches 'Recommend' under their own role


def test_pipeline_accepts_in_memory_rubric(tmp_path):
    profile, _ = build_profile(jd("remote_sensing_analyst.txt"))
    res = run(Options(input_dir=CROSS, output_dir=tmp_path / "o", config=ROOT / "config" / "profiles" / "gis_analyst.yaml",
                      rubric=rubric_from_profile(profile), quiet=True))
    ranked = [c.name for c, e in sorted(res["results"], key=lambda x: -x[1].total)]
    assert ranked[0] == "Lena Okafor"
    assert {d.key for d in res["results"][0][1].dims} >= {"remote_sensing", "stakeholder"}


def test_interview_questions_follow_the_profile_areas():
    r = load_rubric(ROOT / "config" / "profiles" / "surveyor_photogrammetrist.yaml")
    text = (CROSS / "Rhea_Patel_Resume.txt").read_text(encoding="utf-8")
    ev = evaluate_rules(make_candidate([make_doc("r.txt", text, "resume")]), r)
    labels = " ".join(p for p, _ in ev.questions)
    assert "Survey" in labels or "UAV" in labels or "LiDAR" in labels
    assert not any("ArcGIS Enterprise" in q for _, q in ev.questions)
