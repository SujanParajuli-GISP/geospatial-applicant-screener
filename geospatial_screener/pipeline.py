"""Orchestration: discover -> extract -> classify -> group -> evaluate -> report."""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .classify import classify
from .config import Rubric, load_rubric
from .discover import discover
from .extract import extract_document, ocr_available
from .grouping import group_documents
from .models import Candidate, Document, Evaluation
from .redact import find_injection
from .report import (aliases, candidate_markdown, display, report_filename, review_items, write_csv, write_summary,
                     write_xlsx, _rows)
from .scoring import evaluate_rules

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Options:
    input_dir: Path
    output_dir: Path
    config: Path
    engine: str = "rules"           # rules | llm | hybrid
    blind: bool = False
    limit: int | None = None
    only: str | None = None
    workers: int = 4
    top: int = 25
    allow_llm: bool = False
    use_ocr: bool = True
    rubric: Rubric | None = None        # in-memory rubric (e.g. built from a job description); overrides `config`
    max_llm: int | None = None          # cap on candidates sent to the LLM (cost control)
    progress: object | None = None      # optional callable(done, total, message) for UIs
    quiet: bool = False


def log(opts: Options, msg: str) -> None:
    if not opts.quiet:
        print(msg, file=sys.stderr, flush=True)


@dataclass
class Prepared:
    rubric: Rubric
    docs: list[Document]
    dups: list[Document]
    notes: list[str]
    candidates: list[Candidate]


def prepare(opts: Options) -> Prepared:
    """Stages 1-4 (no scoring): everything `scan` and `run` share."""
    rubric = opts.rubric or load_rubric(opts.config)
    out = opts.output_dir
    docs, dups, notes = discover(opts.input_dir, out, PROJECT_ROOT)
    log(opts, f"Found {len(docs)} unique files ({len(dups)} exact duplicates ignored).")
    text_cache = out / "cache" / "text"
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, opts.workers)) as ex:
        futs = {ex.submit(extract_document, d, text_cache, opts.use_ocr): d for d in docs}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                f.result()
            except Exception as e:                          # extract_document should not raise; belt and braces
                d = futs[f]
                d.quality, d.error = "error", f"{type(e).__name__}: {e}"
            if i % 50 == 0 or i == len(docs):
                log(opts, f"  read {i}/{len(docs)} files ({time.time() - t0:.0f}s)")
            if callable(opts.progress):
                opts.progress(i, len(docs), "Reading files")
    for d in docs:
        d.doc_type = classify(d)
    cands = group_documents(docs)
    return Prepared(rubric, docs, dups, notes, cands)


def _evaluate_one(c: Candidate, rubric: Rubric) -> Evaluation:
    ev = evaluate_rules(c, rubric)
    inj = sorted({x for d in c.usable_docs for x in find_injection(d.text)})
    if inj:
        ev.flags.append("possible prompt-injection text in documents: " + "; ".join(inj[:2]))
    return ev


def run(opts: Options) -> dict:
    started = dt.datetime.now()
    prep = prepare(opts)
    rubric, cands = prep.rubric, prep.candidates
    out = opts.output_dir
    (out / "reports").mkdir(parents=True, exist_ok=True)

    if opts.engine in ("llm", "hybrid"):
        if not (opts.allow_llm or rubric["llm"].get("enabled")):
            raise SystemExit("LLM engine requested but not allowed. Redacted applicant text would be sent to the Anthropic API.\n"
                             "Re-run with --allow-llm (or set llm.enabled: true in the config) to confirm.")
    selected = cands
    if opts.only:
        needle = opts.only.lower()
        selected = [c for c in cands if needle in c.name.lower() or needle == c.id.lower()
                    or any(needle in d.filename.lower() for d in c.docs)]
    if opts.limit:
        selected = selected[: opts.limit]
    log(opts, f"Grouped into {len(cands)} candidates; evaluating {len(selected)}.")

    # ---- rules for everyone
    evals: dict[str, Evaluation] = {c.id: _evaluate_one(c, rubric) for c in selected}

    # ---- LLM
    engine = None
    llm_errors = 0
    if opts.engine in ("llm", "hybrid"):
        from .llm import LLMEngine, LLMError
        engine = LLMEngine(rubric, out / "cache" / "llm", blind_name=True)
        cutoff = rubric["hybrid"]["llm_min_rule_score"]
        if opts.engine == "hybrid":
            targets = [c for c in selected if evals[c.id].total >= cutoff and c.usable_docs
                       or (c.has_resume and evals[c.id].recommendation == "Keep on Hold")]
            targets = list({c.id: c for c in targets}.values())
            if opts.max_llm:
                targets = sorted(targets, key=lambda c: -evals[c.id].total)[: opts.max_llm]
        else:
            targets = [c for c in selected if c.usable_docs]
        log(opts, f"LLM ({rubric['llm']['model']}) will evaluate {len(targets)} candidates.")

        def work(c):
            try:
                return c, engine.evaluate(c, evals[c.id]), None
            except LLMError as e:
                return c, None, str(e)

        with ThreadPoolExecutor(max_workers=max(1, min(opts.workers, rubric["llm"]["workers"]))) as ex:
            for i, fut in enumerate(as_completed([ex.submit(work, c) for c in targets]), 1):
                c, llm_ev, err = fut.result()
                if llm_ev:
                    base = evals[c.id]
                    if abs(llm_ev.total - base.total) >= rubric["hybrid"]["disagreement_threshold"]:
                        llm_ev.flags.append(f"engines disagree: rules {base.total:.1f} vs LLM {llm_ev.total:.1f} - review")
                    evals[c.id] = llm_ev
                else:
                    llm_errors += 1
                    evals[c.id].flags.append(f"LLM evaluation failed ({err}); rules score used")
                if i % 10 == 0 or i == len(targets):
                    log(opts, f"  LLM {i}/{len(targets)} done")

    # ---- outputs
    results = [(c, evals[c.id]) for c in selected]
    rel = lambda c, blind: f"reports/{report_filename(c, blind)}"
    for c, e in results:
        (out / "reports" / report_filename(c, opts.blind)).write_text(candidate_markdown(c, e, rubric, opts.blind), encoding="utf-8")
    rows = _rows(results, opts.blind, rel)
    review = review_items(results, rubric, prep.dups, opts.blind)
    for d in prep.docs:
        if d.candidate_id is None:
            n_unassigned = sum(1 for r in review if r[2] == "Unassigned document") + 1
            shown = f"unassigned-{n_unassigned}" if opts.blind else d.rel
            review.append(("", "", "Unassigned document", f"{shown} ({d.doc_type}): not matched to any applicant - check manually"))
    for k, d in enumerate(prep.dups, 1):
        review.append(("", "", "Duplicate file ignored", f"duplicate-{k} is identical to another file (see id_map.csv)" if opts.blind
                       else f"{d.rel} is identical to {d.duplicate_of}"))
    for n in prep.notes:
        review.append(("", "", "Note", n))
    cand_by_id = {c.id: c for c in cands}
    docs_rows = []
    for d in prep.docs + prep.dups:
        c = cand_by_id.get(d.candidate_id or "")
        shown = (aliases(c)[d.filename] if c else f"unassigned-{d.sha[:6]}") if opts.blind else d.rel
        docs_rows.append((shown, d.doc_type, d.quality, d.method, len(d.text), d.candidate_id or "",
                          c.grouping_confidence if c else "", "" if opts.blind else (d.duplicate_of or ""),
                          "" if opts.blind else (d.error or "; ".join(d.warnings))))
    write_csv(rows, out / "shortlist.csv")
    write_xlsx(rows, review, docs_rows, out / "shortlist.xlsx")
    if opts.blind:
        with (out / "id_map.csv").open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["ID", "Name", "Files (alias = real file name)"])
            for c in cands:
                al = aliases(c)
                w.writerow([c.id, c.name, " | ".join(f"{al[d.filename]} = {d.rel}" for d in c.docs)])
            for k, d in enumerate(prep.dups, 1):
                w.writerow(["", "", f"duplicate-{k} = {d.rel} (same as {d.duplicate_of})"])
            for d in prep.docs:
                if d.candidate_id is None:
                    w.writerow(["", "", f"unassigned-{d.sha[:6]} = {d.rel}"])

    finished = dt.datetime.now()
    stats = {"files read": len(prep.docs), "exact duplicates ignored": len(prep.dups),
             "unreadable/needs OCR files": sum(d.quality in ("error", "needs_ocr", "unsupported") for d in prep.docs),
             "OCR available": ocr_available(), "duration (s)": round((finished - started).total_seconds(), 1)}
    if engine:
        stats.update({f"LLM {k}": v for k, v in engine.usage.items()})
        stats["LLM failures (rules fallback)"] = llm_errors
    info = {"started": started.strftime("%Y-%m-%d %H:%M"), "engine": opts.engine, "candidates": len(selected),
            "files": len(prep.docs), "stats": stats}
    write_summary(results, review, info, rubric, opts.blind, opts.top, out / "summary.md")
    (out / "run_log.json").write_text(json.dumps({
        "tool_version": __version__, "rubric_hash": rubric.hash, "rubric_path": str(rubric.path),
        "options": {k: str(v) for k, v in opts.__dict__.items()}, **info,
        "recommendations": {r: sum(e.recommendation == r for _, e in results)
                            for r in ["Highly Recommend", "Recommend", "Keep on Hold", "Reject"]},
    }, indent=2), encoding="utf-8")
    log(opts, f"Done in {stats['duration (s)']}s. Outputs in {out}")
    return {"results": results, "review": review, "info": info, "prep": prep}
