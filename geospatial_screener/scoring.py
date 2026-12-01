"""Deterministic rules engine: evidence-weighted keyword scoring (offline, free, reproducible)."""
from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict

from .config import Rubric
from .models import (CORE_TYPES, COVER_TYPES, RESUME_TYPES, Candidate, DimScore, Document, Evaluation, Evidence,
                     TermDetail)

VERBS = re.compile(r"\b(?:developed|built|designed|created|managed|led|performed|conducted|implemented|automated|analyzed|"
                   r"produced|maintained|integrated|processed|wrote|used|utilized|supported|coordinated|delivered|prepared|"
                   r"generated|migrated|published|configured|administered|trained|collaborated|worked|assisted|improved)\b", re.I)


# --------------------------------------------------------------------------- text preparation
def scoring_text(doc: Document, rubric: Rubric) -> str:
    t = doc.text
    for pat in rubric.get("ignore_phrases", []):
        t = re.sub(pat, " ", t, flags=re.I)
    if doc.doc_type == "cover_letter":
        for pat in rubric.get("cover_letter_ignore_phrases", []):
            t = re.sub(pat, " ", t, flags=re.I)
    return t


def _line_at(text: str, pos: int) -> str:
    a = text.rfind("\n", 0, pos) + 1
    b = text.find("\n", pos)
    return text[a: b if b != -1 else len(text)].strip()


def _is_applied(line: str, min_words: int) -> bool:
    words = len(line.split())
    if words < min_words or "@" in line or line.count("|") >= 2:
        return False
    if line.count(",") >= 4 and not VERBS.search(line):
        return False         # skills-list style line
    return True


def _snippet(text: str, start: int, end: int, limit: int = 220) -> str:
    line = _line_at(text, start)
    # add the following line when the bullet wrapped
    nxt_start = text.find("\n", start)
    if nxt_start != -1 and len(line.split()) < 14:
        nxt = _line_at(text, nxt_start + 1)
        if nxt and not nxt.startswith("•"):
            line = f"{line} {nxt}"
    line = line.lstrip("•-– ").strip()
    if len(line) > limit:
        rel = max(0, start - (text.rfind("\n", 0, start) + 1))
        lo = max(0, rel - limit // 2)
        line = ("…" if lo else "") + line[lo: lo + limit].strip() + "…"
    return re.sub(r"\s+", " ", line)


# --------------------------------------------------------------------------- scoring
def score_dimensions(cand: Candidate, rubric: Rubric) -> list[DimScore]:
    ev = rubric["evidence"]
    docs = [(d, scoring_text(d, rubric)) for d in cand.usable_docs]
    results: list[DimScore] = []
    for dim in rubric.dimensions:
        pts_by_term: list[tuple[float, str, Evidence | None]] = []
        details: list[TermDetail] = []
        missing: list[tuple[float, str]] = []
        for term in dim.terms:
            hits = []                              # (doc, applied, snippet, start)
            for d, text in docs:
                for m in term.pattern.finditer(text):
                    line = _line_at(text, m.start())
                    hits.append((d, _is_applied(line, ev["applied_min_words"]), m, text))
            if not hits:
                missing.append((term.points, term.label))
                continue
            def parts(h):
                d, applied, _, _ = h
                a = 1.0 if applied else ev["list_only_factor"]
                o = 1.0 if d.doc_type in CORE_TYPES else ev["other_doc_factor"]
                return a, o

            best = max(hits, key=lambda h: (parts(h)[0] * parts(h)[1], h[0].doc_type in RESUME_TYPES))
            a_f, o_f = parts(best)
            core_docs = {h[0].sha for h in hits if h[0].doc_type in CORE_TYPES}
            corr = ev["corroboration_factor"] if len(core_docs) >= 2 else 1.0
            cover = ev["cover_only_factor"] if all(h[0].doc_type in COVER_TYPES - RESUME_TYPES for h in hits) else 1.0
            applied_lines = {_line_at(h[3], h[2].start()) for h in hits if h[1]}
            depth = 1.25 if len(applied_lines) >= 3 else 1.0       # repeated applied use across roles/projects
            f = a_f * o_f * corr * cover * depth
            d, _, m, text = best
            snippet = _snippet(text, m.start(), m.end())
            evidence = Evidence(file=d.filename, snippet=snippet, term=term.label)
            pts_by_term.append((term.points * f, term.label, evidence))
            details.append(TermDetail(term=term.label, base=term.points, points=round(term.points * f, 2),
                                      applied=a_f == 1.0, mentions=len(hits), applied_factor=a_f, other_doc_factor=o_f,
                                      corroboration=corr, cover_only=cover, depth=depth, file=d.filename,
                                      doc_type=d.doc_type, snippet=snippet))
        total_pts = sum(p for p, _, _ in pts_by_term)
        raw = 1 + 9 * min(1.0, total_pts / dim.target_points) if pts_by_term else 1.0
        pts_by_term.sort(key=lambda x: -x[0])
        seen_snips, evidence = set(), []
        for p, label, e in pts_by_term:
            if e and e.snippet not in seen_snips:
                seen_snips.add(e.snippet)
                evidence.append(e)
            if len(evidence) >= 5:
                break
        missing.sort(key=lambda x: -x[0])
        results.append(DimScore(key=dim.key, label=dim.table_label, weight=dim.weight, raw=round(raw, 1),
                                evidence=evidence, matched_terms=[l for _, l, _ in pts_by_term],
                                missing_terms=[l for _, l in missing][:5], points=round(total_pts, 1),
                                target=dim.target_points,
                                term_details=sorted(details, key=lambda x: -x.points),
                                unmatched=[(l, p) for p, l in missing]))
    return results


# --------------------------------------------------------------------------- signals
def years_signals(cand: Candidate, rubric: Rubric) -> tuple[int | None, int | None]:
    sig = rubric["signals"]
    ctx = re.compile(sig["years_context_regex"], re.I)
    stated = None
    span_starts: list[int] = []
    this_year = dt.date.today().year
    for d in cand.usable_docs:
        if d.doc_type not in CORE_TYPES:
            continue
        for m in re.finditer(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?)", d.text, re.I):
            window = d.text[max(0, m.start() - 40): m.end() + 110]
            if ctx.search(window) and int(m.group(1)) <= 45:
                stated = max(stated or 0, int(m.group(1)))
        if d.doc_type in RESUME_TYPES:
            for line in d.text.split("\n"):
                if re.search(r"\b(?:b\.?s\.?|m\.?s\.?|ph\.?d|bachelor|master|doctor|university|college|gpa|certificate|diploma|degree|school)\b", line, re.I):
                    continue
                for m in re.finditer(r"\b((?:19|20)\d{2})\s*(?:[-–—]|to)\s*(?:(?:19|20)\d{2}|present|current|now)\b", line, re.I):
                    span_starts.append(int(m.group(1)))
    span = (this_year - min(span_starts)) if span_starts else None
    if span is not None and not (0 <= span <= 50):
        span = None
    return stated, span


def leadership_signal(cand: Candidate, rubric: Rubric) -> tuple[int, str]:
    rx = re.compile(rubric["signals"]["leadership_regex"], re.I)
    seen: set[str] = set()
    best = ""
    for d in cand.usable_docs:
        if d.doc_type not in CORE_TYPES:
            continue
        for line in d.text.split("\n"):
            if len(line.split()) >= 6 and rx.search(line):
                key = line.strip().lower()
                if key not in seen:
                    seen.add(key)
                    if not best:
                        best = re.sub(r"\s+", " ", line.strip().lstrip("•- "))[:220]
    return len(seen), best


def certifications(cand: Candidate, rubric: Rubric) -> list[str]:
    found = []
    text = "\n".join(d.text for d in cand.usable_docs if d.doc_type in CORE_TYPES)
    for c in rubric["signals"]["certifications"]:
        if re.search(c["regex"], text, re.I if c["name"] != "GISP" else 0):
            found.append(c["name"])
    return found


def gate_failures(cand: Candidate, rubric: Rubric) -> list[str]:
    text = "\n".join(scoring_text(d, rubric) for d in cand.usable_docs if d.doc_type in CORE_TYPES)
    failed = []
    for g in rubric["gates"]:
        if not any(re.search(rx, text, re.I) for rx in g["any_regex"]):
            failed.append(g["label"])
    return failed


# --------------------------------------------------------------------------- totals & recommendation
def apply_totals(ev: Evaluation, cand: Candidate, rubric: Rubric) -> None:
    mc = rubric.get("missing_cover_letter", {})
    excluded_key = None
    ev.normalization_note = ""
    if not cand.has_cover and mc.get("mode") == "renormalize_excluding_dimension":
        excluded_key = mc["dimension"]
        ev.normalization_note = mc.get("note", "")
    for d in ev.dims:
        d.excluded = d.key == excluded_key
    included = [d for d in ev.dims if not d.excluded]
    max_pts = sum(d.weight for d in included)
    got = sum(d.raw / 10.0 * d.weight for d in included)
    ev.total = round(got / max_pts * 100, 1) if max_pts else 0.0


def recommend(ev: Evaluation, cand: Candidate, rubric: Rubric) -> None:
    th = rubric["thresholds"]
    t = ev.total
    rec = ("Highly Recommend" if t >= th["highly_recommend"] else
           "Recommend" if t >= th["recommend"] else
           "Keep on Hold" if t >= th["hold"] else "Reject")
    caps = []
    if ev.gate_failures and rec in ("Highly Recommend", "Recommend"):
        rec = "Keep on Hold"
        caps.append("must-have gate failed")
    if not cand.has_resume and rec in ("Highly Recommend", "Recommend"):
        rec = "Keep on Hold"
        caps.append("no readable resume")
    if not cand.usable_docs or all(d.quality == "needs_ocr" for d in cand.docs):
        rec = "Keep on Hold"
        ev.flags.append("no readable text - manual review required (not scored as a rejection)")
    if caps:
        ev.flags.append("recommendation capped: " + ", ".join(caps))
    ev.recommendation = rec


# --------------------------------------------------------------------------- narrative
def build_narrative(ev: Evaluation, cand: Candidate, rubric: Rubric) -> None:
    dims = ev.dims
    strong = sorted((d for d in dims if d.evidence and d.raw >= 4), key=lambda d: -d.weighted)[:5]
    for d in strong:
        top = d.evidence[0]
        terms = ", ".join(d.matched_terms[:4])
        ev.strengths.append((d.label, f"Evidence of {terms}: “{top.snippet}” ({top.file})"))
    if len(ev.strengths) < 3:
        for d in sorted((d for d in dims if d.evidence and d not in strong), key=lambda d: -d.raw):
            if len(ev.strengths) >= 3:
                break
            e = d.evidence[0]
            ev.strengths.append((d.label, f"Limited but present evidence of {', '.join(d.matched_terms[:3])}: “{e.snippet}” ({e.file})"))
    if not ev.strengths:
        ev.strengths.append(("No evidence found", "No SOW-relevant skills were found in the readable text."))

    weak = sorted(dims, key=lambda d: -(d.weight * (10 - d.raw)))
    for d in weak:
        if d.raw >= 6 or len(ev.gaps) >= 3:
            continue
        miss = ", ".join(d.missing_terms[:4])
        if d.excluded:
            continue
        ev.gaps.append((d.label, f"Little or no evidence (score {d.raw}/10). Not seen: {miss}." if miss else f"Limited evidence (score {d.raw}/10)."))
    for g in ev.gate_failures:
        ev.gaps.insert(0, ("Must-have gap", g))
    min_years = rubric["signals"]["min_years_expected"]
    yrs = ev.years_stated if ev.years_stated is not None else ev.career_span
    if yrs is not None and yrs < min_years:
        src = "stated" if ev.years_stated is not None else "estimated from dates, includes non-GIS work"
        ev.gaps.append(("Seniority", f"About {yrs} years of experience ({src}); the role is senior / team lead (expected ≥ {min_years}). Verify scope of responsibility."))
    if not cand.has_cover and ev.normalization_note:
        ev.gaps.append(("Missing document", "No cover letter supplied; stakeholder/communication evidence limited to the resume."))
    if ev.leadership_hits == 0:
        ev.gaps.append(("Leadership", "No clear evidence of leading or mentoring others (team-lead role)."))
    ev.gaps = ev.gaps[:4]
    if len(ev.gaps) < 2:
        lowest = min(dims, key=lambda d: d.raw)
        if lowest.raw >= 8:
            ev.gaps.append(("No material gap in the written materials", f"Weakest area is '{lowest.label}' ({lowest.raw:g}/10). Use the interview to verify ownership, scale and results behind the keywords."))
        else:
            ev.gaps.append(("Needs verification", f"Verify depth in '{lowest.label}' (lowest dimension, {lowest.raw:g}/10) during the technical interview."))

    q = rubric["questions"]
    probe_labels = {d.key: d.probe_label for d in rubric.dimensions}

    def pick(key, threshold=5):
        d = ev.dim(key)
        bank = q.get(key) or {}
        mode = "verify" if d.raw >= threshold else "gap"
        text = (bank.get(mode) or bank.get("verify") or ["Describe the most relevant project you have delivered and your role in it."])[0]
        return text.replace("{terms}", ", ".join(d.matched_terms[:3]) or "these tools")

    # Probe the most heavily weighted areas: the weakest of the top three (a gap to test) and the strongest (a claim to verify).
    scored = sorted((d for d in ev.dims if not d.excluded), key=lambda d: -d.weight)[:3]
    weakest = min(scored, key=lambda d: d.raw)
    strongest = max((d for d in scored if d is not weakest), key=lambda d: d.raw, default=weakest)
    used: set[str] = set()
    for d in ([weakest, strongest] if strongest is not weakest else [weakest]):
        label = probe_labels.get(d.key) or f"{d.label} Probe"
        if label in used:
            label = f"{d.label} Probe"
        used.add(label)
        ev.questions.append((label, pick(d.key)))
    stake = next((d for d in ev.dims if d.key == "stakeholder"), None)
    leads = any(d.key == "project_leadership" for d in ev.dims)
    if not leads and (ev.leadership_hits >= 2 or (stake is not None and stake.raw < 5)):
        ev.questions.append(("Team-Lead Probe", q["leadership"]["verify"][0]))

    top = ", ".join(s[0] for s in ev.strengths[:2])
    gap = ev.gaps[0][0] if ev.gaps else "none identified"
    verdict = {
        "Highly Recommend": "is a strong match for the SOW and should be prioritised for a technical interview",
        "Recommend": "meets most SOW requirements and merits an interview",
        "Keep on Hold": "shows partial alignment; keep available pending stronger candidates or clarification",
        "Reject": "shows limited evidence against the SOW core requirements in the submitted materials",
    }[ev.recommendation]
    ev.justification = (f"Score {ev.total:.1f}/100: the candidate {verdict}. Strongest areas: {top}. "
                        f"Main concern: {gap}.")
    if ev.recommendation == "Reject":
        ev.justification += " This is a screening result from the written materials only; a human should confirm."


def evaluate_rules(cand: Candidate, rubric: Rubric) -> Evaluation:
    ev = Evaluation(engine="rules", dims=score_dimensions(cand, rubric))
    ev.years_stated, ev.career_span = years_signals(cand, rubric)
    ev.leadership_hits, ev.leadership_snippet = leadership_signal(cand, rubric)
    ev.certifications = certifications(cand, rubric)
    ev.gate_failures = gate_failures(cand, rubric) if cand.usable_docs else []
    apply_totals(ev, cand, rubric)
    recommend(ev, cand, rubric)
    build_narrative(ev, cand, rubric)
    ev.rule_total = ev.total
    return ev
