"""Load and compile rubrics.

A rubric can come from three places:
  1. a *profile* file (config/profiles/*.yaml): picks areas from config/skill_library.yaml and weights them;
  2. an in-memory profile dict (e.g. built from a pasted job description, see jd_profile.py);
  3. a legacy single-file rubric that already contains a full `dimensions:` section.
All three end up as the same compiled `Rubric`.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

SEP = r"[\s\-_/]+"
CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
DEFAULT_LIBRARY = CONFIG_DIR / "skill_library.yaml"
PROFILE_DIR = CONFIG_DIR / "profiles"
DEFAULT_PROFILE = PROFILE_DIR / "gis_analyst.yaml"

# profile keys that describe the profile itself rather than overriding a library default
_PROFILE_META = {"profile", "job", "areas", "custom_areas", "gates", "library", "description", "category"}


def term_regex(term: str, is_regex: bool = False) -> str:
    """Turn a human-friendly rubric term into a regex fragment."""
    if is_regex:
        return term
    tokens = term.strip().split()
    parts = []
    for tok in tokens:
        if tok.endswith("*"):
            parts.append(re.escape(tok[:-1]).replace("/", r"\s*/\s*") + r"\w*")
        else:
            parts.append(re.escape(tok).replace("/", r"\s*/\s*"))
    body = SEP.join(parts)
    end = "" if tokens and tokens[-1].endswith("*") else r"(?![A-Za-z0-9])"
    return r"(?<![A-Za-z0-9])" + body + end


@dataclass
class Term:
    label: str
    points: float
    pattern: re.Pattern
    plain_aliases: list[str] = field(default_factory=list)


@dataclass
class Dimension:
    key: str
    label: str
    table_label: str
    weight: float
    target_points: float
    sow: str
    description: str
    terms: list[Term]
    probe_label: str = ""
    cover_letter_dependent: bool = False


@dataclass
class Rubric:
    raw: dict[str, Any]
    dimensions: list[Dimension]
    hash: str
    path: Path | str

    def __getitem__(self, k):
        return self.raw[k]

    def get(self, k, default=None):
        return self.raw.get(k, default)


# --------------------------------------------------------------------------- library & profiles
def load_library(path: str | Path | None = None) -> dict:
    return yaml.safe_load(Path(path or DEFAULT_LIBRARY).read_text(encoding="utf-8"))


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def normalize_weights(weights: list[float]) -> list[float]:
    """Scale to exactly 100 (two decimals), absorbing rounding in the largest weight."""
    total = sum(weights)
    if total <= 0:
        raise ValueError("At least one area needs a weight above zero")
    scaled = [round(w * 100.0 / total, 2) for w in weights]
    scaled[scaled.index(max(scaled))] = round(100.0 - (sum(scaled) - max(scaled)), 2)
    return scaled


def compose_raw(profile: dict, library: dict) -> dict:
    """Profile + library  ->  the flat rubric dict the engines use (legacy `dimensions:` form)."""
    raw = {k: copy.deepcopy(v) for k, v in library.items() if k not in ("areas", "gates", "questions")}
    for k, v in profile.items():
        if k not in _PROFILE_META:
            raw[k] = _deep_merge(raw[k], v) if isinstance(v, dict) and isinstance(raw.get(k), dict) else copy.deepcopy(v)
    raw["job"] = profile["job"]

    areas = profile.get("areas") or []
    custom = profile.get("custom_areas") or {}
    if not areas and not custom:
        raise ValueError("A profile needs at least one area")
    ids = [a["id"] if isinstance(a, dict) else a for a in areas] + list(custom)
    unknown = [a for a in ids if a not in library["areas"] and a not in custom]
    if unknown:
        raise ValueError(f"Unknown area(s) {unknown}; see config/skill_library.yaml for valid names")
    weights =[float(a.get("weight", library["areas"][a["id"]].get("weight", 10))) if isinstance(a, dict) else
               float(library["areas"][a].get("weight", 10)) for a in areas]
    weights += [float(custom[c].get("weight", 10)) for c in custom]
    if len(set(ids)) != len(ids):
        raise ValueError("An area appears twice in the profile")
    weights = normalize_weights(weights)

    dims: dict[str, dict] = {}
    for aid, w in zip(ids, weights):
        if aid in custom:
            area = copy.deepcopy(custom[aid])
        elif aid in library["areas"]:
            area = copy.deepcopy(library["areas"][aid])
        else:
            raise ValueError(f"Unknown area '{aid}' (not in the skill library)")
        area["weight"] = w
        dims[aid] = area
    raw["dimensions"] = dims

    gates = []
    for g in profile.get("gates") or []:
        if isinstance(g, str):
            if g not in library["gates"]:
                raise ValueError(f"Unknown gate '{g}'")
            gates.append({"id": g, **library["gates"][g]})
        else:
            gates.append(g)
    raw["gates"] = gates

    questions = {}
    for aid in ids:
        q = library["questions"].get(aid) or (custom.get(aid) or {}).get("questions")
        questions[aid] = q or {
            "verify": ["You mention {terms}. Describe a project where you applied them: your role, the data, the result."],
            "gap": ["How would you approach a task that requires " + (dims[aid].get("label") or aid) + "?"]}
    questions["leadership"] = library["questions"]["leadership"]
    raw["questions"] = questions

    if "missing_cover_letter" not in profile:
        dep = [aid for aid, d in dims.items() if d.get("cover_letter_dependent")]
        mc = {"note": raw["missing_cover_letter"]["note"]}
        if dep:
            mc.update({"mode": "renormalize_excluding_dimension", "dimension": dep[0]})
        else:
            mc["mode"] = "none"
        raw["missing_cover_letter"] = mc
    return raw


def compile_terms(term_defs: list[dict]) -> list[Term]:
    """Compile an area's `terms:` list into matchers."""
    terms = []
    for t in term_defs:
        is_re = bool(t.get("re"))
        frags = [term_regex(t["t"], is_re)] + [term_regex(a) for a in t.get("a", [])]
        pattern = re.compile("(?:" + "|".join(frags) + ")", re.IGNORECASE)
        terms.append(Term(label=t["t"].replace("*", "") if not is_re else t.get("name", _regex_label(t["t"])),
                          points=float(t["p"]), pattern=pattern))
    return terms


def compile_rubric(raw: dict, source: Path | str = "(in memory)") -> Rubric:
    dims: list[Dimension] = []
    for key, d in raw["dimensions"].items():
        terms = compile_terms(d["terms"])
        dims.append(Dimension(key=key, label=d["label"], table_label=d.get("table_label", d["label"]),
                              weight=float(d["weight"]), target_points=float(d["target_points"]),
                              sow=d.get("sow", ""), description=d.get("description", ""), terms=terms,
                              probe_label=d.get("probe_label") or f"{d.get('table_label', d['label'])} Probe",
                              cover_letter_dependent=bool(d.get("cover_letter_dependent"))))
    total_w = sum(d.weight for d in dims)
    if abs(total_w - 100) > 1e-6:
        raise ValueError(f"Dimension weights must sum to 100, got {total_w}")
    th = raw["thresholds"]
    if not (th["highly_recommend"] > th["recommend"] > th["hold"] >= 0):
        raise ValueError("thresholds must satisfy highly_recommend > recommend > hold >= 0")
    mc = raw.get("missing_cover_letter", {})
    if mc.get("mode") == "renormalize_excluding_dimension" and mc.get("dimension") not in raw["dimensions"]:
        raise ValueError("missing_cover_letter.dimension must name an existing dimension")
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True, default=str).encode()).hexdigest()[:12]
    return Rubric(raw=raw, dimensions=dims, hash=digest, path=source)


def load_rubric(path: str | Path | None = None, library_path: str | Path | None = None) -> Rubric:
    """Load a profile file (or a legacy single-file rubric) and compile it."""
    path = Path(path or DEFAULT_PROFILE)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if "dimensions" in data and "areas" not in data:              # legacy, self-contained rubric
        return compile_rubric(data, path)
    lib_path = library_path or (path.parent / data["library"] if data.get("library") else DEFAULT_LIBRARY)
    return compile_rubric(compose_raw(data, load_library(lib_path)), path)


def rubric_from_profile(profile: dict, library: dict | None = None, source: str = "(built from job description)") -> Rubric:
    return compile_rubric(compose_raw(profile, library or load_library()), source)


def list_profiles(directory: str | Path | None = None) -> list[dict]:
    """Presets shipped in config/profiles, for dropdowns."""
    out = []
    for p in sorted(Path(directory or PROFILE_DIR).glob("*.yaml")):
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        out.append({"id": p.stem, "title": d["job"]["title"], "description": d.get("description", ""),
                    "category": d.get("category", ""), "path": p})
    return out


def _regex_label(pattern: str) -> str:
    """Readable label for a regex term (first plain word found)."""
    m = re.search(r"[A-Za-z]{3,}", pattern.replace("(?-i:", ""))
    return m.group(0) if m else "pattern"
