from geospatial_screener.scoring import evaluate_rules
from tests.conftest import make_candidate, make_doc


def test_strong_candidate_scores_high(rubric, strong_text):
    c = make_candidate([make_doc("r.txt", strong_text, "resume"),
                        make_doc("c.txt", "Dear Hiring Manager, I coordinate with stakeholders and gather requirements. Sincerely, X", "cover_letter")])
    ev = evaluate_rules(c, rubric)
    assert ev.total >= 85 and ev.recommendation == "Highly Recommend"
    assert not ev.gate_failures
    assert ev.years_stated == 12
    assert ev.leadership_hits >= 1
    assert "GISP" in ev.certifications


def test_every_strength_cites_a_file_and_snippet(rubric, strong_text):
    ev = evaluate_rules(make_candidate([make_doc("resume.txt", strong_text, "resume")]), rubric)
    for d in ev.dims:
        for e in d.evidence:
            assert e.file == "resume.txt" and len(e.snippet) > 10
    assert all("resume.txt" in t for _, t in ev.strengths)


def test_no_evidence_means_lowest_score(rubric):
    ev = evaluate_rules(make_candidate([make_doc("r.txt", "Scheduled dental appointments and answered phones. " * 5, "resume")]), rubric)
    assert all(d.raw == 1.0 for d in ev.dims[:4])
    assert ev.recommendation == "Reject"
    assert len(ev.gate_failures) == 2


def test_missing_cover_letter_renormalizes_to_100(rubric, strong_text):
    c = make_candidate([make_doc("r.txt", strong_text, "resume")])
    ev = evaluate_rules(c, rubric)
    assert "90-point scale" in ev.normalization_note
    stake = ev.dim("stakeholder")
    assert stake.excluded
    included = [d for d in ev.dims if not d.excluded]
    expected = sum(d.raw / 10 * d.weight for d in included) / 90 * 100
    assert abs(ev.total - round(expected, 1)) < 0.11
    # a cover letter present -> no note, no exclusion
    c2 = make_candidate([make_doc("r.txt", strong_text, "resume"), make_doc("c.txt", "Dear Hiring Manager " * 20, "cover_letter")])
    ev2 = evaluate_rules(c2, rubric)
    assert ev2.normalization_note == "" and not any(d.excluded for d in ev2.dims)


def test_skills_list_mention_scores_below_applied_use(rubric):
    listed = make_candidate([make_doc("a.txt", "Skills: Python, SQL, ArcPy", "resume")])
    applied = make_candidate([make_doc("b.txt", "Built automated Python workflows with ArcPy that process field data nightly for the agency.", "resume")])
    a = evaluate_rules(listed, rubric).dim("spatial_coding").points
    b = evaluate_rules(applied, rubric).dim("spatial_coding").points
    assert b > a


def test_employer_name_is_not_evidence(rubric):
    txt = ("Dear Hiring Manager, I am writing to apply to Ocean Associates, Inc. for the Geographic Information System Support "
           "specialist role at the NMFS Office of Protected Resources. Sincerely, X")
    ev = evaluate_rules(make_candidate([make_doc("c.txt", txt, "cover_letter")]), rubric)
    assert ev.dim("environmental_carto").raw == 1.0


def test_gate_failure_caps_recommendation(rubric):
    # strong on everything except Esri/QGIS and programming terms is hard to build; check cap logic directly
    from geospatial_screener.scoring import recommend
    c = make_candidate([make_doc("r.txt", "x" * 300, "resume")])
    ev = evaluate_rules(c, rubric)
    ev.total, ev.gate_failures, ev.flags = 90.0, ["No evidence of ArcGIS"], []
    recommend(ev, c, rubric)
    assert ev.recommendation == "Keep on Hold"


def test_unreadable_candidate_is_held_not_rejected(rubric):
    d = make_doc("scan.pdf", "", "resume")
    d.quality = "needs_ocr"
    ev = evaluate_rules(make_candidate([d]), rubric)
    assert ev.recommendation == "Keep on Hold"
    assert any("manual review" in f for f in ev.flags)


def test_report_matches_sow_format(rubric, strong_text):
    from geospatial_screener.report import candidate_markdown
    c = make_candidate([make_doc("r.txt", strong_text, "resume")], name="Priya Raman")
    md = candidate_markdown(c, evaluate_rules(c, rubric), rubric, blind=False)
    for heading in ["### 👤 Candidate Overview", "### 📊 Score Breakdown", "### Key Technical Strengths",
                    "### ⚠️ Technical Gaps & Potential Risks", "### 🎯 Technical Interview Focus Areas & Questions",
                    "### 💡 Final Shortlisting Justification"]:
        assert heading in md
    assert "| Dimension | Weight | Raw Score (1-10) | Weighted Score |" in md
    assert "Priya Raman / C-0001" in md
    blind = candidate_markdown(c, evaluate_rules(c, rubric), rubric, blind=True)
    assert "Priya" not in blind.split("## Evidence")[0]
