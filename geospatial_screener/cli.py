"""Command line interface: scan | run | explain."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from .config import DEFAULT_PROFILE, PROFILE_DIR, list_profiles, load_library, load_rubric, rubric_from_profile
from .jd_profile import build_profile
from .pipeline import PROJECT_ROOT, Options, prepare, run
from .report import candidate_markdown

DEFAULT_CONFIG = DEFAULT_PROFILE


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--input", "-i", default="data/applications", help="folder with applicant files (default: data/applications)")
    p.add_argument("--output", "-o", default="output", help="output folder (default: output)")
    p.add_argument("--config", "-c", default=str(DEFAULT_CONFIG), help="role profile YAML (default: config/profiles/gis_analyst.yaml)")
    p.add_argument("--profile", help="role preset id from config/profiles (run `profiles` to list), e.g. remote_sensing_analyst")
    p.add_argument("--job-description", help="text file with a job description / SOW; the criteria are built from it")
    p.add_argument("--organization", default="", help="employer name (ignored as evidence) when using --job-description")
    p.add_argument("--workers", type=int, default=4, help="parallel file readers / LLM calls")
    p.add_argument("--no-ocr", action="store_true", help="do not attempt OCR")
    p.add_argument("--quiet", "-q", action="store_true")


def _rubric_from_args(a):
    """--job-description > --profile > --config."""
    if getattr(a, "job_description", None):
        text = Path(a.job_description).read_text(encoding="utf-8", errors="ignore")
        profile, analysis = build_profile(text, organization=getattr(a, "organization", ""))
        if not getattr(a, "quiet", False):
            print(f"Criteria built from {a.job_description}: {analysis['title']}", file=sys.stderr)
            print("  areas: " + ", ".join(f"{x['id']} {x['weight']}" for x in analysis["selected"]), file=sys.stderr)
            print("  must-have checks: " + (", ".join(analysis["gates"]) or "none"), file=sys.stderr)
        return rubric_from_profile(profile)
    if getattr(a, "profile", None):
        path = PROFILE_DIR / f"{a.profile}.yaml"
        if not path.exists():
            raise SystemExit(f"Unknown profile '{a.profile}'. Run `python -m geospatial_screener profiles` to list them.")
        return load_rubric(path)
    return None


def _opts(a, **extra) -> Options:
    return Options(input_dir=Path(a.input), output_dir=Path(a.output), config=Path(a.config), workers=a.workers,
                   use_ocr=not a.no_ocr, quiet=a.quiet, rubric=_rubric_from_args(a), **extra)


def cmd_profiles(a) -> int:
    lib = load_library()
    print("Role presets (use with --profile):")
    print()
    cat = ""
    for p in list_profiles():
        if p["category"] != cat:
            cat = p["category"]
            print(f"[{cat}]")
        print(f"  {p['id']:30} {p['title']}")
    print()
    print(f"Skill areas available for custom profiles ({len(lib['areas'])}): " + ", ".join(lib["areas"]))
    return 0


def cmd_build_profile(a) -> int:
    text = Path(a.job_description).read_text(encoding="utf-8", errors="ignore")
    profile, analysis = build_profile(text, organization=a.organization)
    print(f"Job title: {analysis['title']}   minimum years expected: {analysis['years']}")
    print()
    print("Detected skill areas (score = how strongly the posting asks for it):")
    for x in analysis["areas"][:10]:
        mark = f"weight {x['weight']:>2}" if x["weight"] else "not used"
        print(f"  {x['id']:34} {x['score']:6.1f}  {mark}   " + ", ".join(t for t, _, _ in x["terms"][:5]))
    print()
    print("Must-have checks:")
    for g in analysis["gate_options"]:
        print(f"  [{'x' if g['id'] in analysis['gates'] else ' '}] {g['name']} - {g['reason']}")
    if analysis["suggested_terms"]:
        print()
        print("Terms in the posting the library does not know (consider adding as custom keywords): " + ", ".join(analysis["suggested_terms"][:12]))
    if a.save:
        import yaml
        out = Path(a.save)
        header = "# Profile built from " + Path(a.job_description).name + "\n"
        out.write_text(header + yaml.safe_dump(profile, sort_keys=False, allow_unicode=True), encoding="utf-8")
        print()
        print(f"Profile saved to {out}  (edit it, then run with --config {out})")
    return 0


def cmd_scan(a) -> int:
    opts = _opts(a)
    if not opts.input_dir.is_dir():
        print(f"Input folder not found: {opts.input_dir}", file=sys.stderr)
        return 2
    prep = prepare(opts)
    types = Counter(d.doc_type for d in prep.docs)
    quality = Counter(d.quality for d in prep.docs)
    print(f"\nFiles: {len(prep.docs)} unique, {len(prep.dups)} duplicates")
    print("Document types:", dict(types))
    print("Read quality:  ", dict(quality))
    print(f"Candidates: {len(prep.candidates)}  "
          f"(confidence: {dict(Counter(c.grouping_confidence for c in prep.candidates))})")
    print(f"  with resume: {sum(c.has_resume for c in prep.candidates)}   with cover letter: {sum(c.has_cover for c in prep.candidates)}")
    orphans = [d for d in prep.docs if d.candidate_id is None]
    if orphans:
        print(f"\nUnassigned documents ({len(orphans)}) - not matched to an applicant:")
        for d in orphans:
            print(f"  [{d.doc_type}] {d.rel}")
    bad = [d for d in prep.docs if d.quality not in ("ok", "low")]
    if bad:
        print("\nFiles needing attention:")
        for d in bad:
            print(f"  [{d.quality}] {d.rel}  {d.error or '; '.join(d.warnings)}")
    weak = [c for c in prep.candidates if c.grouping_confidence != "high" or not c.has_resume]
    if weak:
        print(f"\nCandidates to verify ({len(weak)}):")
        for c in weak[: a.show]:
            print(f"  {c.id} {c.name} [{c.grouping_confidence}] {', '.join(d.filename for d in c.docs)}")
        if len(weak) > a.show:
            print(f"  ... and {len(weak) - a.show} more (use --show N)")
    if a.list:
        print("\nAll candidates:")
        for c in prep.candidates:
            print(f"  {c.id} {c.name:30.30} [{c.grouping_confidence:6}] " + " | ".join(f"{d.doc_type}:{d.filename}" for d in c.docs))
    return 0


def cmd_run(a) -> int:
    opts = _opts(a, engine=a.engine, blind=a.blind, limit=a.limit, only=a.only, top=a.top, allow_llm=a.allow_llm, max_llm=a.max_llm)
    if not opts.input_dir.is_dir():
        print(f"Input folder not found: {opts.input_dir}", file=sys.stderr)
        return 2
    res = run(opts)
    print(f"\nDone. Open {opts.output_dir / 'shortlist.xlsx'} and {opts.output_dir / 'summary.md'}")
    return 0


def cmd_explain(a) -> int:
    opts = _opts(a, engine="rules", only=a.who, quiet=True)
    from .pipeline import _evaluate_one
    prep = prepare(opts)
    needle = a.who.lower()
    hits = [c for c in prep.candidates if needle in c.name.lower() or needle == c.id.lower()
            or any(needle in d.filename.lower() for d in c.docs)]
    if not hits:
        print("No candidate matches.", file=sys.stderr)
        return 1
    for c in hits[:3]:
        print(candidate_markdown(c, _evaluate_one(c, prep.rubric), prep.rubric, blind=False))
        print("\n" + "=" * 80 + "\n")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="geospatial_screener", description="Screen geospatial applicants against a Statement of Work or job description.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="dry run: list files, document types, candidate grouping, unreadable files")
    _common(s)
    s.add_argument("--list", action="store_true", help="print every candidate and its files")
    s.add_argument("--show", type=int, default=40, help="how many 'to verify' candidates to print")
    s.set_defaults(fn=cmd_scan)

    r = sub.add_parser("run", help="score everyone and write reports")
    _common(r)
    r.add_argument("--engine", choices=["rules", "llm", "hybrid"], default="rules")
    r.add_argument("--allow-llm", action="store_true", help="confirm that redacted text may be sent to the Anthropic API")
    r.add_argument("--blind", action="store_true", help="use IDs instead of names in all outputs (+ id_map.csv)")
    r.add_argument("--limit", type=int, help="only the first N candidates (pilot runs)")
    r.add_argument("--only", help="only candidates whose name/ID/file name contains this text")
    r.add_argument("--top", type=int, default=25, help="rows in the summary table")
    r.add_argument("--max-llm", type=int, help="most candidates to send to Claude (cost cap)")
    r.set_defaults(fn=cmd_run)

    pr = sub.add_parser("profiles", help="list the role presets and skill areas")
    pr.set_defaults(fn=cmd_profiles)

    bp = sub.add_parser("build-profile", help="analyse a job description / SOW and show (or save) the scoring criteria it implies")
    bp.add_argument("job_description", help="text file with the job description")
    bp.add_argument("--organization", default="", help="employer name to ignore as evidence")
    bp.add_argument("--save", help="write the generated profile YAML here")
    bp.set_defaults(fn=cmd_build_profile)

    e = sub.add_parser("explain", help="print the full rules-based report for one candidate")
    _common(e)
    e.add_argument("who", help="name / ID / part of a file name")
    e.set_defaults(fn=cmd_explain)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
