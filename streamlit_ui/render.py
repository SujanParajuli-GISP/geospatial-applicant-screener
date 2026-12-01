"""Applicant detail view: score ring, radar of the dimensions, and tabs with every metric behind the decision."""
from __future__ import annotations

import json
import re

import pandas as pd
import streamlit as st

from . import charts as C
from .theme import DECISION, MUTED, VIOLET


def esc(text: str) -> str:
    """Escape Markdown/LaTeX/HTML metacharacters in applicant-supplied text shown through st.markdown."""
    return re.sub(r"([\\`*_{}\[\]()#+!|$<>~])", r"\\\1", str(text))


# --------------------------------------------------------------------------- hero
def _hero(a: dict) -> None:
    d = a["data"]
    dec, th, cand, sig = d["decision"], d["thresholds"], d["candidate"], d["signals"]
    color, soft, label = DECISION[dec["key"]]
    gap = (f"{th['points_to_advance']} points short of moving forward" if dec["key"] != "advance"
           else f"{dec['score'] - th['recommend']:.1f} points above the advance line")
    tags = [C.tag("Cover letter ✓" if cand["has_cover"] else "No cover letter", "tag-good" if cand["has_cover"] else "tag-weak")]
    yrs = sig["years_stated"] if sig["years_stated"] is not None else sig["career_span"]
    if yrs is not None:
        tags.append(C.tag(f"{'~' if sig['years_stated'] is None else ''}{yrs} yrs experience", "tag-good" if sig["years_ok"] else "tag-weak"))
    if sig["leadership_hits"]:
        tags.append(C.tag(f"Leadership ×{sig['leadership_hits']}"))
    tags += [C.tag(c_, "tag-good") for c_ in sig["certifications"][:3]]
    st.html(f"""
    <div class="gs-detail-hero">
      <div style="display:flex;flex-wrap:wrap;gap:1.4rem;align-items:center;justify-content:space-between">
        <div style="display:flex;gap:1rem;align-items:center;min-width:300px;flex:1">
          {C.avatar(a['name'], 68)}
          <div>
            <div class="gs-eyebrow">{C.esc(d['meta']['position'])}</div>
            <div style="font-size:1.9rem;font-weight:900;letter-spacing:-.02em;line-height:1.1">{C.esc(a['name'])}</div>
            <div style="margin:.45rem 0 .2rem">{C.pill(dec['recommendation'], dec['key'])} {''.join(tags)}</div>
            <div class="gs-sub">engine: {C.esc(d['meta']['engine'])} · criteria {C.esc(d['meta']['rubric_hash'])} · {len(cand['files'])} file(s)</div>
          </div>
        </div>
        <div style="display:flex;gap:1.1rem;align-items:center">
          <div style="text-align:right">
            <div style="font-size:.72rem;letter-spacing:.14em;font-weight:900;color:{MUTED}">DECISION</div>
            <div style="font-size:1.5rem;font-weight:900;color:{color};line-height:1.1">{C.esc(dec['headline'])}</div>
            <div class="gs-sub" style="max-width:260px">{C.esc(dec['sub'])}</div>
            <div style="margin-top:.35rem;font-weight:700;font-size:.85rem">{C.esc(gap)}</div>
          </div>
          {C.ring(dec['score'], color, 138, 14)}
        </div>
      </div>
      {C.scale(dec['score'], th['hold'], th['recommend'], th['highly_recommend'])}
    </div>""")


def _radar_and_bars(a: dict) -> None:
    d = a["data"]
    dims = d["dimensions"]
    c1, c2 = st.columns([5, 6])
    color = DECISION[d["decision"]["key"]][0]
    with c1:
        st.html(f'<div class="gs-card"><h4>Skill profile</h4>{C.radar([x["label"] for x in dims], [x["raw"] for x in dims], color)}'
                f'<div class="gs-sub" style="text-align:center;margin-top:.3rem">Raw score 1–10 in each area the job asks for</div></div>')
    with c2:
        rows = "".join(C.dim_bar_row(x["label"], x["weight"], x["raw"], f"{x['weighted']:.1f}", x["excluded"]) for x in dims)
        note = ""
        if d["score_math"]["normalized"]:
            note = f'<div class="gs-sub" style="margin-top:.6rem">Faded row: left out because no cover letter was supplied; the other {d["score_math"]["included_weight"]:g} points were scaled to 100.</div>'
        st.html(f'<div class="gs-card"><h4>Scores by area <span class="gs-sub" style="font-weight:700">weight · score</span></h4>{rows}{note}</div>')


# --------------------------------------------------------------------------- tabs
def _overview(d: dict) -> None:
    st.html('<div class="gs-card"><h4>Why this decision</h4>' + "".join(
        f'<div class="gs-step"><div class="no">{i}</div><div>{C.esc(s)}</div></div>' for i, s in enumerate(d["reasoning"], 1))
        + f'<div style="background:#f6f2ff;border-radius:12px;padding:.7rem .9rem;margin-top:.7rem;font-weight:700">{C.esc(d["narrative"]["justification"])}</div></div>')
    st.write("")
    c1, c2 = st.columns(2)
    with c1:
        items = "".join(f'<div style="margin:.55rem 0"><span class="tag tag-good">{C.esc(a_)}</span><div style="font-size:.9rem;margin-top:.15rem">{C.esc(t)}</div></div>'
                        for a_, t in d["narrative"]["strengths"]) or '<div class="gs-sub">None identified.</div>'
        st.html(f'<div class="gs-card"><h4>👍 Strengths</h4>{items}</div>')
    with c2:
        items = "".join(f'<div style="margin:.55rem 0"><span class="tag tag-weak">{C.esc(a_)}</span><div style="font-size:.9rem;margin-top:.15rem">{C.esc(t)}</div></div>'
                        for a_, t in d["narrative"]["gaps"]) or '<div class="gs-sub">None identified.</div>'
        st.html(f'<div class="gs-card"><h4>⚠️ Gaps &amp; risks</h4>{items}</div>')
    st.write("")
    qs = "".join(f'<div class="gs-step"><div class="no">{i}</div><div><b>{C.esc(p)}</b><div style="font-size:.92rem">{C.esc(q)}</div></div></div>'
                 for i, (p, q) in enumerate(d["narrative"]["questions"], 1))
    st.html(f'<div class="gs-card"><h4>🎯 Suggested interview questions</h4>{qs}</div>')


def _factor_chips(t: dict) -> str:
    bits = ["applied" if t["applied"] else f"skills list ×{t['applied_factor']}"]
    if t["other_doc_factor"] != 1:
        bits.append(f"non-core doc ×{t['other_doc_factor']}")
    if t["corroboration"] != 1:
        bits.append(f"in 2+ documents ×{t['corroboration']}")
    if t["cover_only"] != 1:
        bits.append(f"cover letter only ×{t['cover_only']}")
    if t["depth"] != 1:
        bits.append(f"used 3+ times ×{t['depth']}")
    return " · ".join(bits)


def _breakdown(d: dict) -> None:
    rows = [{"Area": x["label"] + (" (excluded)" if x["excluded"] else ""), "Weight %": x["weight"], "Raw (1–10)": x["raw"],
             "Evidence points": f"{x['points']:.1f} / {x['target']:g}" if x["target"] else "—",
             "Weighted": None if x["excluded"] else x["weighted"]} for x in d["dimensions"]]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"Raw (1–10)": st.column_config.ProgressColumn("Raw (1–10)", min_value=1, max_value=10, format="%.1f"),
                                "Weighted": st.column_config.NumberColumn(format="%.1f")})
    sm = d["score_math"]
    st.caption((f"Cover letter missing: weighted sum {sm['sum_weighted']} of {sm['included_weight']:g} possible → × 100 ÷ {sm['included_weight']:g} = **{sm['total']:.1f}**. _{sm['note']}_"
                if sm["normalized"] else f"Weighted = raw ÷ 10 × weight. Sum of weighted scores = **{sm['sum_weighted']}**. Raw = 1 + 9 × (evidence points ÷ target points), capped at 10."))
    for i, x in enumerate(d["dimensions"]):
        with st.expander(f"{x['label']} — {x['raw']:g} / 10  ·  {x['points']:.1f} of {x['target']:g} evidence points" if x["target"] else f"{x['label']} — {x['raw']:g} / 10", expanded=(i == 0)):
            if x["notes"]:
                st.caption("Model's rationale: " + " ".join(x["notes"]))
            if x["terms"]:
                df = pd.DataFrame([{"Term": t["term"], "Rubric pts": t["base"], "How it was found": _factor_chips(t), "Earned": t["points"],
                                    "Mentions": t["mentions"], "Seen in": t["file"]} for t in x["terms"]])
                st.dataframe(df, hide_index=True, width="stretch", column_config={"Earned": st.column_config.NumberColumn(format="%.2f")})
            elif not x["evidence"]:
                st.info("No supporting text found for this area, so it scores the minimum (1).")
            if x["unmatched"]:
                with st.popover(f"Rubric terms not found ({len(x['unmatched'])}) — what would have added points"):
                    st.write(", ".join(f"{u['term']} (+{u['base']:g})" for u in x["unmatched"]))


def _evidence(d: dict) -> None:
    for x in d["dimensions"]:
        quotes = "".join(f'<div class="gs-quote">“{C.esc(e["snippet"])}”<small>{C.esc(e["file"])}</small></div>' for e in x["evidence"]) \
            or '<div class="gs-sub">No supporting text found.</div>'
        st.html(f'<div class="gs-card" style="margin-bottom:.7rem"><h4>{C.esc(x["label"])} <span class="tag">{x["raw"]:g}/10</span></h4>{quotes}</div>')


def _documents(d: dict) -> None:
    c1, c2 = st.columns(2)
    with c1:
        rows = "".join(
            f'<div style="padding:.5rem 0;border-bottom:1px solid #f1edff"><b>{C.esc(f["name"])}</b><br>{C.tag(f["type"])}'
            f'{C.tag(f["quality"], "tag-good" if f["quality"] == "ok" else "tag-weak")}<span class="gs-sub">{f["chars"]:,} characters</span>'
            + "".join(f'<div class="gs-sub" style="color:#a76a00">⚠ {C.esc(w)}</div>' for w in f["warnings"])
            + (f'<div class="gs-sub" style="color:#c23b3b">✗ {C.esc(f["error"])}</div>' if f["error"] else "") + "</div>" for f in d["candidate"]["files"])
        st.html(f'<div class="gs-card"><h4>📄 Documents read</h4>{rows}<div class="gs-sub" style="margin-top:.5rem">Resume: '
                f'{"found" if d["candidate"]["has_resume"] else "NOT found"} · Cover letter: {"found" if d["candidate"]["has_cover"] else "not provided"}</div></div>')
    with c2:
        gates = "".join(
            f'<div style="display:flex;gap:.6rem;margin:.55rem 0;align-items:flex-start"><span style="flex:none;width:24px;height:24px;border-radius:50%;color:#fff;'
            f'display:flex;align-items:center;justify-content:center;font-weight:900;background:{"#1fb98a" if g["passed"] else "#ef5b5b"}">{"✓" if g["passed"] else "✗"}</span>'
            f'<div><b>{C.esc(g["name"])}</b><div class="gs-sub">{"Evidence found in the documents." if g["passed"] else C.esc(g["label"])}</div></div></div>'
            for g in d["gates"]) or '<div class="gs-sub">No must-have checks for this role.</div>'
        st.html(f'<div class="gs-card"><h4>✅ Must-have checks</h4>{gates}<div class="gs-sub">A failed check caps the result at “Keep on Hold”.</div></div>')
    st.write("")
    s = d["signals"]
    c3, c4 = st.columns(2)
    with c3:
        sig = (f'<div style="display:flex;justify-content:space-between;margin:.4rem 0"><span>Years stated</span><b>{s["years_stated"] if s["years_stated"] is not None else "—"}</b></div>'
               f'<div style="display:flex;justify-content:space-between;margin:.4rem 0"><span>Career span (estimate)</span><b>{s["career_span"] if s["career_span"] is not None else "—"}</b></div>'
               f'<div style="display:flex;justify-content:space-between;margin:.4rem 0"><span>Expected for this role</span><b>≥ {s["years_expected"]}</b></div>'
               f'<div style="display:flex;justify-content:space-between;margin:.4rem 0"><span>Leadership statements</span><b>{s["leadership_hits"]}</b></div>'
               f'<div style="display:flex;justify-content:space-between;margin:.4rem 0"><span>Certifications</span><b>{C.esc(", ".join(s["certifications"]) or "none seen")}</b></div>')
        quote = f'<div class="gs-quote">“{C.esc(s["leadership_snippet"])}”</div>' if s["leadership_snippet"] else ""
        st.html(f'<div class="gs-card"><h4>🧭 Experience &amp; leadership</h4>{sig}{quote}<div class="gs-sub">Informational; not part of the 100 points.</div></div>')
    with c4:
        flags = "".join(f'<div style="margin:.45rem 0">⚑ {C.esc(f)}</div>' for f in d["flags"]) or '<div class="gs-sub">Nothing flagged.</div>'
        st.html(f'<div class="gs-card"><h4>🚩 Flags for a human</h4>{flags}</div>')
    if d.get("comparison"):
        c = d["comparison"]
        st.write("")
        st.markdown("##### Rules vs Claude")
        st.dataframe(pd.DataFrame([{"Area": x["label"], "Rules": x["rules"], "Claude": x["llm"]} for x in c["dims"]]
                                  + [{"Area": "TOTAL", "Rules": c["rules_total"], "Claude": c["llm_total"]}]), hide_index=True, width="stretch")


def _report(a: dict) -> None:
    c1, c2, _ = st.columns([1, 1, 2])
    c1.download_button("⬇ Report (.md)", a["md"], file_name=f"{a['name']}_screening_report.md".replace(" ", "_"), mime="text/markdown",
                       key=f"md_{a['uid']}", type="primary")
    c2.download_button("⬇ All metrics (.json)", json.dumps(a["data"], indent=2, default=str), file_name=f"{a['name']}_metrics.json".replace(" ", "_"),
                       mime="application/json", key=f"js_{a['uid']}")
    with st.expander("Preview the report", expanded=True):
        st.markdown(a["md"])


def render_detail(a: dict) -> None:
    d = a["data"]
    _hero(a)
    st.write("")
    _radar_and_bars(a)
    st.write("")
    t1, t2, t3, t4, t5 = st.tabs(["Overview", "Score breakdown", "Evidence", "Documents & checks", "Report"])
    with t1:
        _overview(d)
    with t2:
        _breakdown(d)
    with t3:
        _evidence(d)
    with t4:
        _documents(d)
    with t5:
        _report(a)
    st.caption("Screening aid only. It reads the submitted documents, does not verify claims, and a person must confirm any decision.")
