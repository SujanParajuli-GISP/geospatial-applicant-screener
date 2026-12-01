"""Reports: per-candidate Markdown (SOW format), ranked XLSX/CSV, summary.md, needs-review list."""
from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

from .config import Rubric
from .models import RECOMMENDATIONS, Candidate, Document, Evaluation
from .redact import redact_name

REC_FILL = {"Highly Recommend": "C6EFCE", "Recommend": "DDEBF7", "Keep on Hold": "FFF2CC", "Reject": "F8CBAD"}


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:40] or "candidate"


def aliases(cand: Candidate) -> dict[str, str]:
    """Blind-mode file aliases: real file names often contain the applicant's name."""
    return {d.filename: f"{d.doc_type}-{i}" for i, d in enumerate(cand.docs, 1)}


def scrub(text: str, cand: Candidate) -> str:
    for fn, al in sorted(aliases(cand).items(), key=lambda kv: -len(kv[0])):
        text = text.replace(fn, al)
    return redact_name(text, cand.name)


def display(cand: Candidate, blind: bool) -> str:
    return cand.id if blind else f"{cand.name} / {cand.id}"


def report_filename(cand: Candidate, blind: bool) -> str:
    return f"{cand.id}.md" if blind else f"{cand.id}_{slug(cand.name)}.md"


def rank_key(item: tuple[Candidate, Evaluation]):
    c, e = item
    yrs = e.years_stated if e.years_stated is not None else (e.career_span or 0)
    return (-e.total, -e.leadership_hits, -yrs, c.id)


# --------------------------------------------------------------------------- markdown
def candidate_markdown(cand: Candidate, ev: Evaluation, rubric: Rubric, blind: bool) -> str:
    job = rubric["job"]
    L: list[str] = []
    L += ["### 👤 Candidate Overview",
          f"* **Candidate Name / ID:** {display(cand, blind)}",
          f"* **Applied Position:** {job['applied_position']}",
          f"* **Overall Fit Score:** {ev.total:.1f} / 100",
          f"* **Shortlist Recommendation:** {ev.recommendation}",
          "", "---", "", "### 📊 Score Breakdown",
          "| Dimension | Weight | Raw Score (1-10) | Weighted Score |",
          "| :--- | :---: | :---: | :---: |"]
    for d in ev.dims:
        wt = "n/a (excluded)" if d.excluded else f"{d.weighted:.1f}"
        L.append(f"| {d.label} | {d.weight:g}% | {d.raw:g} / 10 | {wt} |")
    L.append(f"| **Total Score** | **100%** | — | **{ev.total:.0f} / 100** |" if ev.total == int(ev.total)
             else f"| **Total Score** | **100%** | — | **{ev.total:.1f} / 100** |")
    if ev.normalization_note:
        L += ["", f"*{ev.normalization_note}*"]
    L += ["", "---", "", "### Key Technical Strengths"]
    L += [f"* **{a}:** {t}" for a, t in ev.strengths] or ["* None identified."]
    L += ["", "### ⚠️ Technical Gaps & Potential Risks"]
    L += [f"* **{a}:** {t}" for a, t in ev.gaps] or ["* None identified."]
    L += ["", "---", "", "### 🎯 Technical Interview Focus Areas & Questions"]
    L += [f"{i}. **[{p}]:** {q}" for i, (p, q) in enumerate(ev.questions, 1)]
    L += ["", "---", "", "### 💡 Final Shortlisting Justification", ev.justification, ""]

    # appendix (outside the SOW format)
    L += ["---", "", "## Evidence & Flags (added by the tool)", ""]
    L.append(f"* **Engine:** {ev.engine}" + (f" (rules-only score was {ev.rule_total:.1f})" if ev.engine == "llm" and ev.rule_total is not None else ""))
    L.append(f"* **Grouping confidence:** {cand.grouping_confidence}" + (f" - {'; '.join(cand.grouping_reasons)}" if cand.grouping_reasons else ""))
    yrs = []
    if ev.years_stated is not None:
        yrs.append(f"stated: {ev.years_stated} yrs")
    if ev.career_span is not None:
        yrs.append(f"career span from dated roles: ~{ev.career_span} yrs (estimate)")
    L.append(f"* **Experience:** {', '.join(yrs) or 'not determinable'}")
    L.append(f"* **Leadership indicators:** {ev.leadership_hits} line(s)" + (f" - “{ev.leadership_snippet}”" if ev.leadership_snippet else ""))
    L.append(f"* **Certifications seen:** {', '.join(ev.certifications) or 'none'}")
    if ev.gate_failures:
        L.append("* **Must-have gates failed:** " + "; ".join(ev.gate_failures))
    for f in cand.flags + ev.flags:
        L.append(f"* ⚑ {f}")
    L += ["", "**Files used**", "", "| File | Type | Read quality | Characters |", "| :--- | :--- | :--- | ---: |"]
    for d in cand.docs:
        L.append(f"| {d.filename} | {d.doc_type} | {d.quality}{' (' + '; '.join(d.warnings) + ')' if d.warnings else ''} | {len(d.text):,} |")
    L += ["", "**Evidence by dimension**", ""]
    for d in ev.dims:
        L.append(f"*{d.label}* — {d.raw:g}/10" + (f" · matched: {', '.join(d.matched_terms[:8])}" if d.matched_terms and ev.engine == 'rules' else ""))
        for e in d.evidence[:3]:
            L.append(f"  * “{e.snippet}” — *{e.file}*")
        L.append("")
    md = "\n".join(L)
    return scrub(md, cand) if blind else md


# --------------------------------------------------------------------------- needs review
def review_items(results: list[tuple[Candidate, Evaluation]], rubric: Rubric, dups: list[Document],
                 blind: bool = False) -> list[tuple[str, str, str, str]]:
    items = []
    th = rubric["thresholds"]
    for c, e in results:
        for d in c.docs:
            if d.quality == "needs_ocr":
                items.append((c.id, c.name, "Needs OCR", f"{d.filename}: scanned/image - no text layer"))
            elif d.quality in ("error", "unsupported"):
                items.append((c.id, c.name, "Unreadable file", f"{d.filename}: {d.error}"))
            elif d.quality == "low":
                items.append((c.id, c.name, "Low-quality text", f"{d.filename}: {'; '.join(d.warnings)}"))
        if c.grouping_confidence != "high":
            items.append((c.id, c.name, "Grouping", f"{c.grouping_confidence} confidence: {'; '.join(c.grouping_reasons) or 'single file'} "
                          f"[{', '.join(d.filename for d in c.docs)}]"))
        if not c.has_resume:
            items.append((c.id, c.name, "No resume", "No readable resume/CV found; scored on other documents only"))
        if e.gate_failures and e.total >= th["recommend"]:
            items.append((c.id, c.name, "Gate failed", "; ".join(e.gate_failures)))
        for t in (th["highly_recommend"], th["recommend"], th["hold"]):
            if abs(e.total - t) <= 3:
                items.append((c.id, c.name, "Borderline", f"{e.total:.1f} is within 3 points of the {t} threshold"))
                break
        for f in e.flags:
            if "disagree" in f or "injection" in f or "not found verbatim" in f or "manual review" in f or "API" in f:
                items.append((c.id, c.name, "Flag", f))
    if blind:
        by_id = {c.id: c for c, _ in results}
        items = [(i, "(blind)", cat, scrub(detail, by_id[i]) if i in by_id else detail) for i, _, cat, detail in items]
    return items


# --------------------------------------------------------------------------- tables
def _rows(results, blind, out_rel):
    rows = []
    for rank, (c, e) in enumerate(sorted(results, key=rank_key), 1):
        rows.append({
            "Rank": rank, "ID": c.id, "Name": "(blind)" if blind else c.name, "Score": e.total,
            "Recommendation": e.recommendation, "Engine": e.engine,
            "Rules score": e.rule_total if e.rule_total is not None else e.total,
            **{d.label: d.raw for d in e.dims},
            "Years (stated)": e.years_stated if e.years_stated is not None else "",
            "Career span (est.)": e.career_span if e.career_span is not None else "",
            "Leadership lines": e.leadership_hits, "Certifications": ", ".join(e.certifications),
            "Cover letter": "yes" if c.has_cover else "NO", "Files": len(c.docs),
            "Grouping": c.grouping_confidence,
            "Top strength": (e.strengths[0][0] if e.strengths else ""),
            "Key gap": (e.gaps[0][0] + ": " + e.gaps[0][1][:90] if e.gaps else ""),
            "Flags": (scrub(" | ".join(c.flags + e.flags), c) if blind else " | ".join(c.flags + e.flags))[:300],
            "Report": out_rel(c, blind),
        })
    return rows


def write_csv(rows, path: Path):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["Rank"])
        w.writeheader()
        w.writerows(rows)


def write_xlsx(rows, review, docs_rows, path: Path):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    def sheet(ws, header, data, widths=None):
        ws.append(header)
        for r in data:
            ws.append([r.get(h, "") for h in header] if isinstance(r, dict) else list(r))
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F3864")
            c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for i, h in enumerate(header, 1):
            w = (widths or {}).get(h, min(40, max(10, len(str(h)) + 2)))
            ws.column_dimensions[get_column_letter(i)].width = w

    ws = wb.active
    ws.title = "Ranked"
    header = list(rows[0].keys()) if rows else ["Rank"]
    sheet(ws, header, rows, {"Name": 28, "Recommendation": 18, "Key gap": 50, "Flags": 50, "Report": 34, "Top strength": 34})
    ri = header.index("Recommendation") + 1 if rows else None
    if ri:
        for r in range(2, ws.max_row + 1):
            cell = ws.cell(row=r, column=ri)
            cell.fill = PatternFill("solid", fgColor=REC_FILL.get(cell.value, "FFFFFF"))
    ws2 = wb.create_sheet("Needs Review")
    sheet(ws2, ["ID", "Name", "Category", "Detail"], review, {"Name": 28, "Category": 18, "Detail": 110})
    ws3 = wb.create_sheet("Files")
    fh = ["File", "Type", "Read quality", "Method", "Characters", "Candidate ID", "Grouping", "Duplicate of", "Notes"]
    sheet(ws3, fh, docs_rows, {"File": 55, "Notes": 70, "Duplicate of": 40})
    wb.save(path)


def write_summary(results, review, run_info: dict, rubric: Rubric, blind: bool, top: int, path: Path):
    counts = Counter(e.recommendation for _, e in results)
    ranked = sorted(results, key=rank_key)
    L = ["# Shortlist Summary", "",
         f"Run: {run_info['started']} · engine **{run_info['engine']}** · rubric `{rubric.hash}` · {run_info['candidates']} candidates from {run_info['files']} files", "",
         "## Recommendations", "", "| Recommendation | Candidates |", "| :--- | ---: |"]
    for r in RECOMMENDATIONS:
        L.append(f"| {r} | {counts.get(r, 0)} |")
    L += ["", f"## Top {min(top, len(ranked))}", "",
          "| # | Candidate | Score | Recommendation | Yrs | Lead | Cover | Top gap |", "| ---: | :--- | ---: | :--- | ---: | ---: | :---: | :--- |"]
    for i, (c, e) in enumerate(ranked[:top], 1):
        yrs = e.years_stated if e.years_stated is not None else (f"~{e.career_span}" if e.career_span else "")
        L.append(f"| {i} | {c.id if blind else c.name} | {e.total:.1f} | {e.recommendation} | {yrs} | {e.leadership_hits} | "
                 f"{'yes' if c.has_cover else 'no'} | {e.gaps[0][0] if e.gaps else ''} |")
    cats = Counter(r[2] for r in review)
    L += ["", "## Needs human review", ""]
    L += [f"* **{k}:** {v}" for k, v in cats.most_common()] or ["* Nothing flagged."]
    L += ["", "See the *Needs Review* sheet in `shortlist.xlsx` for details.", "",
          "## Run statistics", ""]
    for k, v in run_info.get("stats", {}).items():
        L.append(f"* {k}: {v}")
    L += ["", "> This ranking is a screening aid built from keyword/LLM evidence in the submitted documents. "
          "Verify the evidence for every candidate you act on."]
    path.write_text("\n".join(L), encoding="utf-8")
