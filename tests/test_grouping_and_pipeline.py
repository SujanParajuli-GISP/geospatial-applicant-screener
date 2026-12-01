from pathlib import Path

from geospatial_screener.classify import classify
from geospatial_screener.grouping import content_names_match, filename_tokens, group_documents, names_match
from geospatial_screener.pipeline import Options, run
from tests.conftest import ROOT, make_doc

SAMPLE = ROOT / "examples" / "sample_applications"


def test_filename_tokens_strip_noise():
    assert filename_tokens("Adam_Gartelman_Cover_Letter.pdf") == ["adam", "gartelman"]
    assert filename_tokens("BluPatterson_Resume .docx") == ["blu", "patterson"]
    assert filename_tokens("Resume (2).pdf") == []


def test_name_matching_rules():
    assert names_match(["d", "cobb"], ["daniel", "cobb"])
    assert not names_match(["daniel", "cobb"], ["daniel", "parras"])
    assert content_names_match("Carlos J. Martinez Jr", "Carlos Martinez")
    assert not content_names_match("Juan Carlos Defriend", "Juan-Carlos Torres")


def test_generic_filenames_grouped_by_shared_email():
    r = make_doc("Resume.pdf", "MARCUS HALE\nPortland | m@example.org\nEDUCATION\nEXPERIENCE\n" + "work " * 50, "resume")
    c = make_doc("Cover Letter.pdf", "Dear Hiring Manager,\nI am writing to apply.\nSincerely,\nMarcus Hale\nm@example.org", "cover_letter")
    other = make_doc("Resume2.pdf", "PAT LEE\npat@example.org\nEDUCATION\nEXPERIENCE\n" + "work " * 50, "resume")
    cands = group_documents([r, c, other])
    assert len(cands) == 2
    assert {len(x.docs) for x in cands} == {2, 1}


def test_same_first_name_people_are_not_merged():
    a = make_doc("a.pdf", "DANIEL COBB\ndc@example.org\nEDUCATION\nEXPERIENCE\n" + "w " * 60, "resume")
    b = make_doc("b.pdf", "DANIEL PARRAS\ndp@example.org\nEDUCATION\nEXPERIENCE\n" + "w " * 60, "resume")
    assert len(group_documents([a, b])) == 2


def test_classifier_uses_content_when_filename_is_generic():
    cover = make_doc("Ocean Associates.docx", "Dear Hiring Manager,\nI am excited to apply for the position.\nSincerely,\nA B", "other")
    assert classify(cover) == "cover_letter"
    assert classify(make_doc("DD214.pdf", "x", "other")) == "credential"
    assert classify(make_doc("York_transcript.pdf", "x", "other")) == "transcript"


def test_full_run_on_sample_ranks_as_expected(tmp_path):
    out = tmp_path / "out"
    res = run(Options(input_dir=SAMPLE, output_dir=out, config=ROOT / "config" / "profiles" / "gis_analyst.yaml", quiet=True))
    ranked = [c.name for c, e in sorted(res["results"], key=lambda x: -x[1].total)]
    assert ranked[0] == "Priya Raman" and ranked[1] == "Tomas Berg"
    assert set(ranked[2:]) == {"Marcus Hale", "Elena Voss", "Sam Rivera"}
    for f in ("shortlist.xlsx", "shortlist.csv", "summary.md", "run_log.json"):
        assert (out / f).exists()
    assert len(list((out / "reports").glob("*.md"))) == 5
    sam = next(e for c, e in res["results"] if c.name == "Sam Rivera")
    assert any("injection" in f for f in sam.flags)


def test_blind_mode_hides_names(tmp_path):
    out = tmp_path / "out"
    run(Options(input_dir=SAMPLE, output_dir=out, config=ROOT / "config" / "profiles" / "gis_analyst.yaml", blind=True, quiet=True))
    for f in list((out / "reports").glob("*.md")) + [out / "summary.md", out / "shortlist.csv"]:
        text = f.read_text(encoding="utf-8-sig")
        assert "Priya" not in text.split("## Evidence")[0] and "Raman" not in text.split("## Evidence")[0], f.name
    assert "Priya Raman" in (out / "id_map.csv").read_text(encoding="utf-8-sig")


def test_rerun_uses_cache_and_is_deterministic(tmp_path):
    out = tmp_path / "out"
    o = Options(input_dir=SAMPLE, output_dir=out, config=ROOT / "config" / "profiles" / "gis_analyst.yaml", quiet=True)
    a = run(o)
    b = run(o)
    assert [(c.name, e.total) for c, e in a["results"]] == [(c.name, e.total) for c, e in b["results"]]
    assert list((out / "cache" / "text").glob("*.json"))


def test_llm_requires_opt_in(tmp_path):
    import pytest
    with pytest.raises(SystemExit):
        run(Options(input_dir=SAMPLE, output_dir=tmp_path / "o", config=ROOT / "config" / "profiles" / "gis_analyst.yaml",
                    engine="llm", quiet=True))
