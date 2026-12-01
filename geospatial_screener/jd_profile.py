"""Build a scoring profile from a pasted job description or Statement of Work.

Offline and deterministic: the text is searched with the same term library used to score applicants, so the
criteria applicants are judged on come from the words the employer actually used.

  analyze_job_text()   -> which skill areas the posting emphasises, with the terms and counts that show it
  build_profile()      -> a profile dict (areas + weights + must-have checks + signals) ready for rubric_from_profile()
  suggest_custom_terms() -> tool/product names in the posting that the library does not know
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import compile_terms, load_library

SECTION_FACTORS = {"required": 1.5, "duties": 1.2, "default": 1.0, "preferred": 0.7, "skip": 0.0}

RE_REQ = re.compile(r"^\W*(?:required|requirements?|minimum|basic|must[- ]have|qualifications?|what you(?:'|’)?ll need|"
                    r"what we(?:'|’)?re looking for|you have|you bring|skills? (?:and|&) experience|education and experience)\b", re.I)
RE_PREF = re.compile(r"^\W*(?:preferred|desired|nice[- ]to[- ]have|bonus|a plus|ideal(?:ly)?|additional (?:qualifications|skills))\b", re.I)
RE_DUTY = re.compile(r"^\W*(?:responsibilit|duties|what you(?:'|’)?ll do|the role|key tasks|scope of work|statement of work|tasks|"
                     r"essential functions|day[- ]to[- ]day)\b", re.I)
RE_SKIP = re.compile(r"^\W*(?:about (?:us|the company|the team)|benefits|salary|compensation|pay range|equal (?:employment )?opportunity|"
                     r"eeo|how to apply|perks|our (?:team|company|mission|culture|values)|why join|working conditions|physical)\b", re.I)
INLINE_REQ = re.compile(r"\b(?:required|must have|must be|minimum|essential)\b", re.I)
INLINE_PREF = re.compile(r"\b(?:preferred|desired|nice to have|a plus|bonus|ideally)\b", re.I)

ROLE_WORDS = re.compile(r"analyst|specialist|engineer|developer|scientist|manager|technician|cartographer|surveyor|coordinator|"
                        r"lead\b|architect|administrator|director|intern|consultant|photogrammetrist|pilot|programmer|officer|"
                        r"geographer|planner|researcher|professor|editor", re.I)

# soft/leadership areas are handled specially; the rest compete on score
LEGACY_AREAS = {"environmental_carto"}      # compound area of the original SOW; replaced by domain_environmental + cartography_design
SOFT_AREA = "stakeholder"
LEADERSHIP_AREA = "project_leadership"

# which must-have check goes with which area
AREA_GATES = {
    "remote_sensing": "remote_sensing_tools", "geoai_ml": "data_science_stack", "web_gis_development": "software_development",
    "data_engineering_cloud": "software_development", "photogrammetry_uav": "survey_mapping_tools", "lidar_3d": "survey_mapping_tools",
    "surveying_geodesy": "survey_mapping_tools", "cartography_design": "cartography_tools",
}

COMMON_WORDS = set("""The This That These Those Our Your Their We You They Experience Ability Strong Knowledge Skills Working Work Years
Year Bachelor Master Masters Degree Preferred Required Requirements Responsibilities Duties Qualifications Equal Opportunity Employer
Benefits Salary Location Remote Hybrid Onsite Full Time Part Position Role Team Company Position Job Title Summary Overview About
Proficiency Familiarity Understanding Excellent Good Demonstrated Proven Minimum Basic Advanced Senior Junior Lead Principal Associate
United States American Applicants Candidates Candidate Applicant Must Will Should Can May Also And For With From Into Such Including
Other Related Relevant Similar Equivalent Plus Bonus Salary Range Pay Duty Task Tasks Support Provide Develop Maintain Perform Assist
Monday Friday January February March April May June July August September October November December""".split())
COMMON_ACRONYMS = {"USA", "EEO", "PTO", "AND", "THE", "FOR", "ALL", "USD", "ID", "AM", "PM", "OR", "IT", "HR", "VA", "DC", "NY", "CA", "TX", "US", "UK", "EU"}


@dataclass
class AreaMatch:
    id: str
    label: str
    score: float
    terms: list[tuple[str, int, float]] = field(default_factory=list)      # (term label, mentions, strongest section factor)


def _line_modes(lines: list[str]) -> list[str]:
    mode, out = "default", []
    for ln in lines:
        s = ln.strip()
        header = bool(s) and (len(s) <= 70 or s.endswith(":"))
        if header and RE_SKIP.match(s):
            mode = "skip"
        elif header and RE_PREF.match(s):
            mode = "preferred"
        elif header and RE_REQ.match(s):
            mode = "required"
        elif header and RE_DUTY.match(s):
            mode = "duties"
        out.append(mode)
    return out


def _line_factor(line: str, mode: str) -> float:
    f = SECTION_FACTORS[mode]
    if mode == "skip":
        return f
    if INLINE_PREF.search(line):
        f = min(f, 0.7)
    elif INLINE_REQ.search(line):
        f = max(f, 1.5)
    return f


def analyze_job_text(text: str, library: dict | None = None) -> list[AreaMatch]:
    """Score every library area by how strongly the posting asks for it."""
    library = library or load_library()
    lines = text.splitlines() or [text]
    modes = _line_modes(lines)
    factors = [_line_factor(ln, m) for ln, m in zip(lines, modes)]
    results = []
    for aid, area in library["areas"].items():
        if aid in LEGACY_AREAS:
            continue
        total, found = 0.0, []
        for term in compile_terms(area["terms"]):
            hits = [factors[i] for i, ln in enumerate(lines) if factors[i] > 0 and term.pattern.search(ln)]
            if not hits:
                continue
            strongest = max(hits)
            repeat = 0.25 * min(len(hits) - 1, 3) * (sum(hits) / len(hits))
            total += term.points * (strongest + repeat)
            found.append((term.label, len(hits), strongest))
        if total > 0:
            found.sort(key=lambda x: -(x[1] * x[2]))
            results.append(AreaMatch(aid, area["table_label"], round(total, 1), found))
    results.sort(key=lambda a: -a.score)
    return results


# --------------------------------------------------------------------------- title, years, gates
def extract_title(text: str) -> str:
    lines = [l.strip() for l in text.splitlines() if l.strip()][:8]
    for l in lines:
        m = re.match(r"(?:job\s+title|position(?:\s+title)?|role)\s*[:\-–]\s*(.+)", l, re.I)
        if m:
            return m.group(1).strip()[:90]
    for l in lines:
        if len(l) <= 90 and ROLE_WORDS.search(l) and not l.endswith("."):
            left = re.split(r"\s+[-–—|@]\s+|\s+at\s+", l, maxsplit=1)[0].strip()
            return (left if ROLE_WORDS.search(left) else l).strip()
    return "Geospatial role (from job description)"


def extract_min_years(text: str, library: dict | None = None) -> int:
    ctx = re.compile((library or load_library())["signals"]["years_context_regex"], re.I)
    found, any_exp = [], []
    for m in re.finditer(r"(\d{1,2})\s*\+?\s*(?:or more\s+)?(?:years?|yrs?)", text, re.I):
        window = text[max(0, m.start() - 60): m.end() + 120]
        if re.search(r"experience", window, re.I) and int(m.group(1)) <= 25:
            any_exp.append(int(m.group(1)))
            if ctx.search(window):
                found.append(int(m.group(1)))
    if found:
        return max(found)
    if any_exp:                       # a posting for a geospatial role: its stated experience requirement applies
        return max(any_exp)
    low = text.lower()
    if re.search(r"\b(?:senior|lead|principal|manager|director)\b", low):
        return 7
    if re.search(r"\b(?:entry[- ]level|junior|intern|internship|associate)\b", low):
        return 1
    return 3


def suggest_gates(text: str, selected: list[str], library: dict) -> list[dict]:
    """Must-have checks implied by the posting. `default_on` only when the posting states the need as required."""
    lines = text.splitlines() or [text]
    modes = _line_modes(lines)
    req_text = " ".join(l for l, m in zip(lines, modes) if m == "required" or INLINE_REQ.search(l))
    out, seen = [], set()

    def add(gid: str, reason: str, on: bool):
        if gid in library["gates"] and gid not in seen:
            seen.add(gid)
            out.append({"id": gid, "name": library["gates"][gid]["name"], "reason": reason, "default_on": on})

    gis_re = re.compile(library["gates"]["gis_software"]["any_regex"][0], re.I)
    if gis_re.search(req_text):
        add("gis_software", "GIS software is named as a requirement", True)
    elif gis_re.search(text):
        add("gis_software", "GIS software is mentioned in the posting", False)
    for aid in selected[:3]:
        gid = AREA_GATES.get(aid)
        if gid:
            add(gid, f"core skill area: {aid.replace('_', ' ')}", True)
    prog = re.compile(library["gates"]["programming"]["any_regex"][0], re.I)
    if prog.search(req_text) and not seen & {"software_development", "data_science_stack"}:
        add("programming", "Python/R/SQL is named as a requirement", True)
    return out


def suggest_custom_terms(text: str, library: dict | None = None, limit: int = 20) -> list[str]:
    """Product or tool names in the posting that the library has no term for (suggestions to review)."""
    library = library or load_library()
    patterns = [t.pattern for a in library["areas"].values() for t in compile_terms(a["terms"])]
    counts: dict[str, int] = {}
    for line in text.splitlines():
        for p in patterns:                                  # blank out everything the library already understands
            line = p.sub(" ", line)
        for m in re.finditer(r"(?<![\w.])([A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+|[A-Z]{3,6}[0-9]{0,2}|[A-Z][a-z]+(?: [A-Z][a-z]+){1,2})(?![\w])", line):
            tok = m.group(1).strip()
            start = m.start()
            sentence_start = start == 0 or line[max(0, start - 2):start] in (". ", "• ", "- ", "* ")
            camel = bool(re.search(r"[a-z][A-Z]", tok)) or tok.isupper()
            multi = " " in tok
            words = tok.split()
            if tok in COMMON_WORDS or tok in COMMON_ACRONYMS or all(w in COMMON_WORDS for w in words):
                continue
            if sentence_start and not camel and not multi:
                continue
            counts[tok] = counts.get(tok, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    return [t for t, _ in ranked[:limit]]


# --------------------------------------------------------------------------- weights
def _int_weights(raw: list[float], total: int) -> list[int]:
    s = sum(raw)
    exact = [r * total / s for r in raw]
    out = [int(x) for x in exact]
    for i in sorted(range(len(exact)), key=lambda i: exact[i] - out[i], reverse=True)[: total - sum(out)]:
        out[i] += 1
    return out


def build_profile(text: str, library: dict | None = None, *, title: str | None = None, organization: str = "",
                  custom_keywords: list[str] | None = None, custom_weight: int = 10, max_areas: int = 6,
                  min_area_score: float = 4.0, soft_weight: int = 10, min_years: int | None = None,
                  selected_gates: list[str] | None = None) -> tuple[dict, dict]:
    """Return (profile, analysis). `analysis` explains every choice so a person can review and override it."""
    library = library or load_library()
    if len(text.split()) < 15:
        raise ValueError("The job description is too short to analyse (paste the full text).")
    matches = analyze_job_text(text, library)
    by_id = {m.id: m for m in matches}

    ranked = [m for m in matches if m.id not in (SOFT_AREA, LEADERSHIP_AREA) and m.score >= min_area_score]
    floor = max(min_area_score, 0.25 * ranked[0].score) if ranked else min_area_score
    # a secondary area must be backed by at least two distinct terms and a quarter of the leading area's evidence
    tech = [m for i, m in enumerate(ranked) if i == 0 or (len(m.terms) >= 2 and m.score >= floor)][:max_areas]
    lead = by_id.get(LEADERSHIP_AREA)
    use_lead = bool(lead and lead.score >= min_area_score * 2)
    if not tech and not use_lead:
        raise ValueError("No geospatial skill areas could be recognised in this text. Check that it is a geospatial job description, "
                         "or choose a role preset or areas manually.")
    n_custom = custom_weight if custom_keywords else 0
    soft = soft_weight if SOFT_AREA in library["areas"] else 0
    pool = 100 - soft - n_custom
    entries = [(m.id, m.score ** 0.85) for m in tech]
    if use_lead:
        entries.append((LEADERSHIP_AREA, lead.score ** 0.85 * 0.8))
    # cap any area at 45% and drop areas that would get less than 5 points, then rescale
    for _ in range(3):
        tot = sum(w for _, w in entries)
        shares = [(a, w / tot * pool) for a, w in entries]
        shares = [(a, min(s, 45.0)) for a, s in shares]
        entries = [(a, s) for a, s in shares if s >= 5.0] or shares[:1]
    ints = _int_weights([w for _, w in entries], pool)
    areas = [{"id": a, "weight": w} for (a, _), w in zip(entries, ints)]
    if soft:
        areas.append({"id": SOFT_AREA, "weight": soft})

    profile: dict = {"job": {"title": (title or extract_title(text)).strip(),
                             "applied_position": (title or extract_title(text)).strip(),
                             "seniority_note": "Criteria derived from the job description"},
                     "areas": areas}
    custom_terms = [k.strip() for k in (custom_keywords or []) if k.strip()]
    if custom_terms:
        profile["custom_areas"] = {"jd_requirements": {
            "table_label": "Job-Specific Requirements", "label": "Job-Specific Requirements",
            "weight": n_custom, "target_points": max(6, round(len(custom_terms) * 3 * 0.6)),
            "sow": "Tools and requirements named in the job description that are not part of the standard skill library",
            "description": "Evidence of the specific products, standards or skills the posting asks for.",
            "terms": [{"t": k, "p": 3} for k in custom_terms]}}
    chosen = [a["id"] for a in areas]
    gate_opts = suggest_gates(text, chosen, library)
    use_gates = selected_gates if selected_gates is not None else [g["id"] for g in gate_opts if g["default_on"]]
    profile["gates"] = use_gates
    years = min_years if min_years is not None else extract_min_years(text, library)
    profile["signals"] = {"min_years_expected": years}
    ignore = []
    for name in {organization.strip(), profile["job"]["title"]} - {""}:
        if len(name) >= 4:
            ignore.append(r"\s+".join(re.escape(w) for w in name.split()))
    if ignore:
        profile["ignore_phrases"] = ignore
        if organization.strip():
            profile["cover_letter_ignore_phrases"] = [ignore[0]] if len(ignore) == 1 else [p for p in ignore if organization.split()[0].lower() in p.lower()]

    analysis = {
        "title": profile["job"]["title"], "years": years,
        "areas": [{"id": m.id, "label": m.label, "score": m.score, "terms": m.terms[:10],
                   "weight": next((a["weight"] for a in areas if a["id"] == m.id), 0)} for m in matches],
        "selected": areas, "gate_options": gate_opts, "gates": use_gates,
        "suggested_terms": suggest_custom_terms(text, library),
    }
    return profile, analysis
