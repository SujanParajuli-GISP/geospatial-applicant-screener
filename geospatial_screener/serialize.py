"""Turn an Evaluation into a plain, JSON-safe dict that holds *every* metric behind a decision.

Used by the web app to explain a result; kept free of web code so the CLI or notebooks can use it too.
"""
from __future__ import annotations

import datetime as dt

from . import __version__
from .config import Rubric
from .models import Candidate, Evaluation

DECISION_TEXT = {
    "advance": ("MOVES FORWARD", "Recommended to move forward to the interview stage."),
    "review": ("NEEDS HUMAN REVIEW", "On hold: the written materials are not conclusive. A person should look before deciding."),
    "decline": ("DOES NOT MOVE FORWARD", "Not shortlisted on the written materials alone."),
}


def band_for(total: float, rubric: Rubric) -> str:
    th = rubric["thresholds"]
    if total >= th["highly_recommend"]:
        return "Highly Recommend"
    if total >= th["recommend"]:
        return "Recommend"
    if total >= th["hold"]:
        return "Keep on Hold"
    return "Reject"


def decision_key(recommendation: str, rubric: Rubric) -> str:
    d = rubric.get("decisions") or {"advance": ["Highly Recommend", "Recommend"], "review": ["Keep on Hold"], "decline": ["Reject"]}
    for key in ("advance", "review", "decline"):
        if recommendation in d.get(key, []):
            return key
    return "review"


def _reasoning(cand: Candidate, ev: Evaluation, rubric: Rubric, key: str) -> list[str]:
    th = rubric["thresholds"]
    band = band_for(ev.total, rubric)
    steps = [f"The overall fit score is {ev.total:.1f} / 100 (weighted sum of the {len(ev.dims)} scoring dimensions)."]
    ladder = (f"Bands: Highly Recommend ≥ {th['highly_recommend']}, Recommend ≥ {th['recommend']}, "
              f"Keep on Hold ≥ {th['hold']}, otherwise Reject.")
    steps.append(f"That score falls in the “{band}” band. {ladder}")
    if band != ev.recommendation:
        capped = []
        if ev.gate_failures:
            capped.append("a must-have requirement was not evidenced (see Must-have checks)")
        if not cand.has_resume:
            capped.append("no readable resume was found")
        if not cand.usable_docs:
            capped.append("no readable text could be extracted")
        steps.append(f"The recommendation was capped from “{band}” to “{ev.recommendation}” because "
                     + ("; ".join(capped) or "of the flags below") + ".")
    adv = rubric["decisions"]["advance"] if rubric.get("decisions") else ["Highly Recommend", "Recommend"]
    if key == "advance":
        steps.append(f"“{ev.recommendation}” is an advance outcome, so the application moves forward.")
    elif key == "review":
        gap = th["recommend"] - ev.total
        steps.append(f"“{ev.recommendation}” is not an advance outcome; it needs a person’s review. "
                     + (f"It is {gap:.1f} points below the Recommend threshold ({th['recommend']})." if gap > 0 else ""))
    else:
        steps.append(f"“{ev.recommendation}” is below the hold threshold ({th['hold']}), so the application does not move forward "
                     f"on its written materials ({th['hold'] - ev.total:.1f} points short of Keep on Hold, "
                     f"{th['recommend'] - ev.total:.1f} short of Recommend).")
    if ev.normalization_note:
        steps.append(ev.normalization_note + " The Stakeholder Collaboration dimension was left out and the other 90 points were scaled to 100.")
    return steps


def evaluation_to_dict(cand: Candidate, ev: Evaluation, rubric: Rubric, comparison: dict | None = None) -> dict:
    th = rubric["thresholds"]
    key = decision_key(ev.recommendation, rubric)
    headline, sub = DECISION_TEXT[key]

    included = [d for d in ev.dims if not d.excluded]
    inc_weight = sum(d.weight for d in included)
    sum_weighted = sum(d.raw / 10 * d.weight for d in included)

    dims = []
    for d in ev.dims:
        dims.append({
            "key": d.key, "label": d.label, "weight": d.weight, "raw": d.raw, "weighted": d.weighted,
            "excluded": d.excluded, "points": d.points, "target": d.target,
            "pct": round(min(100.0, d.raw / 10 * 100), 1),
            "terms": [vars(t) | {"points": round(t.points, 2)} for t in d.term_details],
            "unmatched": [{"term": t, "base": p} for t, p in d.unmatched],
            "evidence": [{"file": e.file, "snippet": e.snippet} for e in d.evidence],
            "notes": d.matched_terms if ev.engine == "llm" else [],
        })

    gates = [{"name": g.get("name", g["id"]), "label": g["label"], "passed": g["label"] not in ev.gate_failures}
             for g in rubric["gates"]]
    yrs_expected = rubric["signals"]["min_years_expected"]
    yrs = ev.years_stated if ev.years_stated is not None else ev.career_span

    return {
        "meta": {"tool_version": __version__, "rubric_hash": rubric.hash, "engine": ev.engine,
                 "created": dt.datetime.now().isoformat(timespec="seconds"),
                 "position": rubric["job"]["applied_position"]},
        "candidate": {
            "name": cand.name,
            "has_resume": cand.has_resume, "has_cover": cand.has_cover,
            "files": [{"name": d.filename, "type": d.doc_type, "quality": d.quality, "method": d.method,
                       "chars": len(d.text), "warnings": d.warnings, "error": d.error} for d in cand.docs],
        },
        "decision": {"key": key, "headline": headline, "sub": sub, "recommendation": ev.recommendation,
                     "score": ev.total, "rules_score": ev.rule_total,
                     "band_before_caps": band_for(ev.total, rubric)},
        "thresholds": {"highly_recommend": th["highly_recommend"], "recommend": th["recommend"], "hold": th["hold"],
                       "points_to_advance": round(max(0.0, th["recommend"] - ev.total), 1),
                       "points_above_decline": round(ev.total - th["hold"], 1)},
        "reasoning": _reasoning(cand, ev, rubric, key),
        "score_math": {"included_weight": inc_weight, "sum_weighted": round(sum_weighted, 2),
                       "normalized": bool(ev.normalization_note), "total": ev.total,
                       "note": ev.normalization_note},
        "gates": gates,
        "dimensions": dims,
        "signals": {"years_stated": ev.years_stated, "career_span": ev.career_span, "years_expected": yrs_expected,
                    "years_ok": (yrs is None) or yrs >= yrs_expected,
                    "leadership_hits": ev.leadership_hits, "leadership_snippet": ev.leadership_snippet,
                    "certifications": ev.certifications},
        "narrative": {"strengths": ev.strengths, "gaps": ev.gaps, "questions": ev.questions,
                      "justification": ev.justification},
        "flags": cand.flags + ev.flags,
        "scoring_rules": {k: rubric["evidence"][k] for k in rubric["evidence"]},
        "comparison": comparison,
    }
