"""Skill-gap report and learning plan for job seekers.

Input is the same evaluation dict the hiring side uses (`serialize.evaluation_to_dict`), so an applicant sees the
score an employer's tool would compute, translated into: where they stand, what to improve, and what to study.
Resources come from config/learning_resources.yaml (Sujan Parajuli's resources, projects and GitHub, with path
structure modelled on Spatial Thoughts).
"""
from __future__ import annotations

import urllib.parse
from functools import lru_cache
from pathlib import Path

import yaml

CATALOG = Path(__file__).resolve().parent.parent / "config" / "learning_resources.yaml"
LEVEL_ORDER = {"Beginner": 0, "Intermediate": 1, "Advanced": 2}
STRONG, DEVELOPING = 70.0, 40.0


@lru_cache(maxsize=1)
def catalog() -> dict:
    cat = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    cat["by_id"] = {r["id"]: r for r in cat["resources"]}
    return cat


def youtube_search_url(query: str) -> str:
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query)


def standing(score: float, thresholds: dict) -> dict:
    """Plain-language position for a job seeker (same cut-offs the employer's screen uses)."""
    if score >= thresholds["recommend"]:
        return {"key": "strong", "label": "Strong match", "text": "On these materials you would likely be moved forward for this role."}
    if score >= thresholds["hold"]:
        return {"key": "possible", "label": "Possible match",
                "text": "A reviewer would look closely. A few targeted improvements could move you into the strong range."}
    return {"key": "building", "label": "Building toward this role",
            "text": "The materials do not yet show enough of what this role asks for. The plan below shows what to build and how to show it."}


def _level(pct: float) -> str:
    return "strong" if pct >= STRONG else "developing" if pct >= DEVELOPING else "gap"


def gap_report(data: dict) -> list[dict]:
    """Per scoring area: where the applicant stands and the specific terms the resume did not demonstrate."""
    out = []
    for d in data["dimensions"]:
        if d["excluded"]:
            continue
        shown = [t for t in d["terms"] if t["points"] > 0]
        listed_only = [t["term"] for t in d["terms"] if t["mentions"] and not t["applied"]]
        missing = [u["term"] for u in sorted(d["unmatched"], key=lambda u: -u["base"])]
        out.append({"key": d["key"], "label": d["label"], "weight": d["weight"], "pct": d["pct"], "raw": d["raw"],
                    "level": _level(d["pct"]), "shown": [t["term"] for t in shown][:8],
                    "listed_only": listed_only[:6], "missing": missing[:8]})
    return out


def resume_tips(data: dict) -> list[str]:
    """Concrete, resume-writing fixes drawn from how the scoring treats evidence."""
    tips: list[str] = []
    gaps = gap_report(data)
    listed = [t for g in gaps for t in g["listed_only"]]
    if listed:
        tips.append("These skills appear only in a list, so they earn reduced credit: **" + ", ".join(dict.fromkeys(listed[:6])) +
                    "**. Add a bullet for each saying what you did with it, the scale, and the result.")
    for g in data["gates"]:
        if not g["passed"]:
            tips.append(f"Required by this role but not found: *{g['label'].replace('No evidence of ', '')}*. If you have it, state it plainly with a project example.")
    sig = data["signals"]
    if not sig["years_ok"]:
        tips.append(f"The role expects about {sig['years_expected']}+ years. State your total years of experience in your summary, and make dated roles easy to read.")
    if not sig["certifications"]:
        tips.append("No certifications were detected. If you hold GISP, Esri, or similar credentials, list them with the year.")
    if not data["candidate"]["has_cover"]:
        tips.append("No cover letter was provided. A short one is where you show communication and stakeholder skills, which a resume rarely proves.")
    for f in data["candidate"]["files"]:
        if f["quality"] in ("poor", "empty") or f["error"]:
            tips.append(f"**{f['name']}** was hard to read automatically ({f['error'] or f['quality']}). Use a text-based PDF or DOCX, not a scan or image.")
    weak = [g for g in gaps if g["level"] == "gap"]
    if weak:
        tips.append("Quantify your work: counts, areas, data volumes, accuracy, time saved. Numbers make every area score higher than adjectives do.")
    return tips


def _resource_card(r: dict) -> dict:
    src = catalog()["sources"][r["source"]]
    return {"id": r["id"], "title": r["title"], "url": r["url"], "colab": r.get("colab"), "kind": r["kind"], "level": r["level"],
            "blurb": r.get("blurb", ""), "tools": r.get("tools", []), "availability": r.get("availability"), "source": src["label"],
            "source_url": src["url"]}


def resources_for_area(area_id: str, pct: float = 0.0, limit: int = 4) -> list[dict]:
    """Resources for one area, ordered so beginners see foundations first and strong candidates see advanced items."""
    cat = catalog()
    items = [r for r in cat["resources"] if area_id in r.get("areas", [])]
    target = 0 if pct < 35 else 1 if pct < STRONG else 2

    def order(r):
        lvl = LEVEL_ORDER.get(r["level"], 1)
        return (abs(lvl - target), r.get("availability") == "On request", lvl)
    return [_resource_card(r) for r in sorted(items, key=order)[:limit]]


def channels_for_area(area_id: str, limit: int = 3) -> list[dict]:
    cat = catalog()
    return [{"name": c["name"], "url": c["url"]} for c in cat["channels"] if area_id in c["areas"]][:limit]


def video_search_for_area(area_id: str, label: str) -> dict:
    q = catalog()["youtube_queries"].get(area_id) or f"{label} tutorial GIS"
    return {"query": q, "url": youtube_search_url(q)}


def path_for_profile(profile_id: str | None) -> dict | None:
    for p in catalog()["paths"]:
        if profile_id in p["profiles"]:
            return p
    return None


def get_path(path_id: str) -> dict:
    return next(p for p in catalog()["paths"] if p["id"] == path_id)


def path_steps(path: dict) -> list[dict]:
    by = catalog()["by_id"]
    return [_resource_card(by[s]) for s in path["steps"]]


def plan_from_gaps(gaps: list[dict], profile_id: str | None = None, tips: list[str] | None = None, max_focus: int = 5) -> dict:
    """Prioritised plan: biggest weighted shortfalls first, each with resources, channels and a video search.

    `gaps` items need: key, label, weight, pct (and optionally missing / listed_only) - so a saved assessment can be re-planned
    without keeping any resume text."""
    gaps = [dict(g, level=_level(g["pct"]), priority=(100 - g["pct"]) * g["weight"]) for g in gaps]
    focus = [g for g in sorted(gaps, key=lambda g: -g["priority"]) if g["level"] != "strong"][:max_focus]
    items = [{**g, "resources": resources_for_area(g["key"], g["pct"]), "channels": channels_for_area(g["key"]),
              "video": video_search_for_area(g["key"], g["label"])} for g in focus]
    strengths = [g for g in sorted(gaps, key=lambda g: -g["pct"]) if g["level"] == "strong"]
    return {"focus": items, "strengths": strengths, "path": path_for_profile(profile_id), "tips": tips or []}


def build_plan(data: dict, profile_id: str | None = None, max_focus: int = 5) -> dict:
    return plan_from_gaps(gap_report(data), profile_id, resume_tips(data), max_focus)


def slim_gaps(gaps: list[dict]) -> list[dict]:
    """What is safe to keep when a user saves an assessment: scores and the rubric terms still missing - no resume text."""
    return [{"key": g["key"], "label": g["label"], "weight": g["weight"], "pct": g["pct"], "missing": g["missing"]} for g in gaps]
