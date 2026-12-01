"""Dashboard, pipeline board, add-applicants and help views."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from geospatial_screener.config import PROFILE_DIR
from geospatial_screener.extract import SUPPORTED
from geospatial_screener.pipeline import PROJECT_ROOT, Options, run
from geospatial_screener.single import UploadedFile, UploadError, evaluate_files

from . import charts as C
from . import state, store
from .auth import llm_ready
from .render import render_detail
from .theme import AMBER, CORAL, DECISION, MINT, MUTED, SKY, VIOLET

DOC_TYPES = sorted(e.lstrip(".") for e in SUPPORTED)
LABEL = {k: v[2] for k, v in DECISION.items()}


def goto(page: str) -> None:
    st.session_state["_goto"] = page
    st.rerun()


def open_applicant(uid: str) -> None:
    st.session_state["selected"] = uid
    goto("🗂️ Pipeline")


# =========================================================================== dashboard
def _hero(title: str, text: str) -> str:
    return (f'<div class="gs-hero"><i class="s1"></i><i class="s2"></i><i class="s3"></i><i class="s4"></i><i class="s5"></i>'
            f'<div class="gs-eyebrow">Geospatial Applicant Screener</div><h1>{title}</h1><p>{text}</p></div>')


def dashboard_view() -> None:
    rubric = state.rubric()
    apps = store.ranked()
    if not apps:
        st.html(_hero("Screen smarter.<br>Shortlist faster.",
                      "Upload resumes, see who moves forward, and exactly why — scored against the requirements of your geospatial job, "
                      "with quoted evidence for every point."))
        c1, c2, c3 = st.columns(3)
        for col, icon, title, text, btn, target in (
            (c1, "🎯", "1 · Set the job criteria", f"Currently scoring for <b>{C.esc(rubric['job']['title'])}</b>. Pick a role, or paste your job description and let the screener build the criteria.", "Choose criteria", "🎯 Job criteria"),
            (c2, "➕", "2 · Add applicants", "Upload one resume, or import a whole folder of applications (any file names, or a ZIP) and rank them all at once.", "Add applicants", "➕ Add applicants"),
            (c3, "🗂️", "3 · Review the pipeline", "See a board of who moves forward, who needs a look, and who does not, with a score and evidence for each.", "Open pipeline", "🗂️ Pipeline"),
        ):
            with col:
                st.html(f'<div class="gs-card" style="min-height:170px"><div style="font-size:1.8rem">{icon}</div><h4>{title}</h4><div class="gs-sub">{text}</div></div>')
                if st.button(btn, key=f"empty_{target}", width="stretch"):
                    goto(target)
        st.write("")
        st.html('<div class="gs-card" style="display:flex;gap:1rem;align-items:center;justify-content:space-between;flex-wrap:wrap">'
                '<div><h4 style="margin:0">No data handy? Try it with sample applicants</h4>'
                '<div class="gs-sub">Loads 10 fictional applicants (GIS, remote sensing, web GIS, survey, cartography…) and scores them against your current criteria.</div></div></div>')
        if st.button("✨ Load sample applicants", type="primary"):
            with st.spinner("Scoring sample applicants…"):
                load_samples()
            st.rerun()
        return

    c = store.counts()
    th = rubric["thresholds"]
    st.html(f'<div class="gs-eyebrow">Overview</div><div class="gs-title">Hiring dashboard</div>'
            f'<div class="gs-sub" style="margin-bottom:1rem">Scoring for <b>{C.esc(rubric["job"]["title"])}</b> · {c["total"]} applicants screened</div>')
    stale = [a for a in apps if a["data"]["meta"]["rubric_hash"] != rubric.hash]
    if stale:
        st.warning(f"{len(stale)} applicant(s) were scored with different criteria than the ones now active. Re-add them to re-score, or clear the list.", icon="⚠️")

    k = st.columns(5)
    tiles = [("👥", c["total"], "Applicants", "#f1edff", VIOLET), ("🚀", c["advance"], "Move forward", "#e3f8f0", MINT),
             ("👀", c["review"], "Need review", "#fff3dc", AMBER), ("🚫", c["decline"], "Do not move", "#fde8e8", CORAL),
             ("⭐", f"{c['top']:.0f}", "Top score", "#e8f0ff", SKY)]
    for col, (ic, v, lab, bg, fg) in zip(k, tiles):
        col.html(C.kpi(ic, v, lab, bg, fg))
    st.write("")

    g1, g2 = st.columns([3, 2])
    with g1:
        st.html(f'<div class="gs-card"><h4>Score distribution <span class="gs-sub" style="font-weight:700">average {c["avg"]:.0f}</span></h4>'
                f'{C.histogram([a["score"] for a in apps], th["hold"], th["recommend"])}'
                f'<div class="gs-sub" style="margin-top:.5rem">Dashed lines: <b style="color:{AMBER}">review</b> from {th["hold"]:g}, '
                f'<b style="color:{MINT}">moves forward</b> from {th["recommend"]:g}.</div></div>')
    with g2:
        parts = [(LABEL["advance"], c["advance"], MINT), (LABEL["review"], c["review"], AMBER), (LABEL["decline"], c["decline"], CORAL)]
        st.html(f'<div class="gs-card"><h4>Decisions</h4><div style="display:flex;gap:1.2rem;align-items:center;flex-wrap:wrap">'
                f'{C.donut(parts)}{C.legend(parts)}</div></div>')
    st.write("")

    l1, l2 = st.columns([3, 2])
    with l1:
        st.html('<div class="gs-card" style="padding-bottom:.4rem"><h4>🏆 Top applicants</h4></div>')
        for a in apps[:6]:
            colr = DECISION[a["decision"]][0]
            row, btn = st.columns([6, 1])
            row.html(f'<div class="gs-app">{C.avatar(a["name"])}<div style="flex:1"><div class="nm">{C.esc(a["name"])}</div>'
                     f'<div class="mt">{C.pill(a["recommendation"], a["decision"])} '
                     f'{C.esc(a["data"]["narrative"]["strengths"][0][0]) if a["data"]["narrative"]["strengths"] else ""}</div></div>{C.ring(a["score"], colr, 50, 6, "", 14)}</div>')
            if btn.button("Open", key=f"top_{a['uid']}"):
                open_applicant(a["uid"])
        if len(apps) > 6 and st.button("View all in the pipeline →"):
            goto("🗂️ Pipeline")
    with l2:
        flagged = [a for a in apps if a["data"]["flags"] or any(not g["passed"] for g in a["data"]["gates"])]
        cats: dict[str, int] = {}
        for _, _, cat, _ in st.session_state.get(store.REVIEW_KEY, []):
            if cat not in ("Duplicate file ignored", "Note"):
                cats[cat] = cats.get(cat, 0) + 1
        items = "".join(f'<div style="display:flex;gap:.5rem;margin:.5rem 0;align-items:center">{C.avatar(a["name"], 28)}'
                        f'<div style="flex:1"><b style="font-size:.88rem">{C.esc(a["name"])}</b><div class="gs-sub" style="font-size:.76rem">'
                        f'{C.esc((a["data"]["flags"] or ["Must-have check failed"])[0][:70])}</div></div></div>' for a in flagged[:5])
        chips = "".join(C.tag(f"{k} · {v}", "tag-weak") for k, v in sorted(cats.items(), key=lambda kv: -kv[1])[:6])
        st.html(f'<div class="gs-card"><h4>🔔 Needs attention</h4>{chips or ""}{items or "<div class=gs-sub>Nothing flagged.</div>"}</div>')
        st.write("")
        st.html(f'<div class="gs-card"><h4>🎯 Active criteria</h4>{C.stacked_bar([(d.table_label, d.weight) for d in rubric.dimensions])}</div>')
        if st.button("Edit criteria", key="dash_edit"):
            goto("🎯 Job criteria")


# =========================================================================== pipeline
def pipeline_view() -> None:
    sel = store.get(st.session_state.get("selected"))
    if sel:
        if st.button("← Back to pipeline"):
            st.session_state.pop("selected", None)
            st.rerun()
        render_detail(sel)
        return
    apps = store.ranked()
    st.html('<div class="gs-eyebrow">Step 3</div><div class="gs-title">Applicant pipeline</div>')
    if not apps:
        st.info("No applicants yet. Add some from **➕ Add applicants**, or load the sample applicants on the dashboard.")
        return
    f1, f2, f3 = st.columns([3, 2, 2])
    q = f1.text_input("Search", placeholder="Search by name…", label_visibility="collapsed")
    min_score = f2.slider("Minimum score", 0, 100, 0, label_visibility="collapsed", help="Only show applicants at or above this score")
    view = f3.segmented_control("View", ["Board", "Table"], default="Board", label_visibility="collapsed") or "Board"
    shown = [a for a in apps if (not q or q.lower() in a["name"].lower()) and a["score"] >= min_score]
    st.caption(f"{len(shown)} of {len(apps)} applicants")

    if view == "Table":
        df = store.dataframe()
        df = df[df["Name"].isin([a["name"] for a in shown])]
        ev = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="pipe_table",
                          column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f")})
        if ev.selection.rows:
            name = df.iloc[ev.selection.rows[0]]["Name"]
            hit = next((a for a in shown if a["name"] == name), None)
            if hit:
                st.session_state["selected"] = hit["uid"]
                st.rerun()
        st.caption("Select a row to open the applicant.")
        return

    limit = st.session_state.get("board_limit", 12)
    cols = st.columns(3)
    for col, key in zip(cols, ("advance", "review", "decline")):
        mine = [a for a in shown if a["decision"] == key]
        colr, _, label = DECISION[key]
        with col:
            st.html(f'<div class="gs-colhead"><i class="dot" style="background:{colr}"></i><b>{label}</b><span class="n">{len(mine)}</span></div>')
            for a in mine[:limit]:
                top = a["data"]["narrative"]["strengths"][0][0] if a["data"]["narrative"]["strengths"] else ""
                gap = a["data"]["narrative"]["gaps"][0][0] if a["data"]["narrative"]["gaps"] else ""
                warn = "⚑ " if a["data"]["flags"] else ""
                st.html(f'<div class="gs-app">{C.avatar(a["name"])}<div style="flex:1;min-width:0"><div class="nm">{C.esc(a["name"])}</div>'
                        f'<div class="mt">{C.pill(a["recommendation"], key)}</div>'
                        f'<div style="margin-top:.3rem">{C.tag(top[:26], "tag-good") if top else ""}{C.tag(gap[:26], "tag-weak") if gap and key != "advance" else ""}</div>'
                        f'<div class="mt">{warn}{C.esc(a["added"])}</div></div>{C.ring(a["score"], colr, 54, 6, "", 15)}</div>')
                if st.button("Open applicant", key=f"open_{a['uid']}", width="stretch"):
                    st.session_state["selected"] = a["uid"]
                    st.rerun()
            if len(mine) > limit and st.button(f"Show more ({len(mine) - limit})", key=f"more_{key}"):
                st.session_state["board_limit"] = limit + 20
                st.rerun()
            if not mine:
                st.html('<div class="gs-sub" style="text-align:center;padding:1.2rem;border:2px dashed #e4dcff;border-radius:14px">Nobody here</div>')


# =========================================================================== add applicants
def _clean(name: str, i: int) -> str:
    return f"{i:03d}_" + (re.sub(r"[^\w.\- ()]", "_", Path(name.replace("\\", "/")).name) or "file")


def load_samples() -> None:
    root = PROJECT_ROOT / "examples"
    with tempfile.TemporaryDirectory(prefix="demo_in_") as tin:
        n = 0
        for sub in ("sample_applications", "cross_domain"):
            for f in sorted((root / sub).glob("*.txt")):
                shutil.copy(f, Path(tin) / f"{sub[:3]}_{f.name}")
                n += 1
        _run_bulk(Path(tin), False, False, 0)


def _run_bulk(inp: Path, blind: bool, use_llm: bool, cap: int, bar=None) -> int:
    rubric = state.rubric()
    with tempfile.TemporaryDirectory(prefix="screen_out_") as tout:
        opts = Options(input_dir=inp, output_dir=Path(tout), config=PROFILE_DIR / "gis_analyst.yaml", rubric=rubric,
                       engine="hybrid" if use_llm else "rules", blind=blind, allow_llm=use_llm, max_llm=cap if use_llm else None,
                       workers=2, quiet=True,
                       progress=(lambda done, total, msg: bar.progress(min(1.0, done / max(1, total)) * 0.85, text=f"{msg} {done}/{total}")) if bar else None)
        res = run(opts)
        return store.add_run_results(res["results"], rubric, blind, res["review"])


def add_view() -> None:
    st.html('<div class="gs-eyebrow">Step 2</div><div class="gs-title">Add applicants</div>'
            f'<div class="gs-sub" style="margin-bottom:1rem">Scoring for <b>{C.esc(state.rubric()["job"]["title"])}</b> — '
            f'<a href="#" style="display:none"></a>change the job on the Job criteria tab.</div>')
    t1, t2 = st.tabs(["One applicant", "Import many (bulk)"])
    with t1:
        _single_form()
    with t2:
        _bulk_form()


def _single_form() -> None:
    st.html('<div class="gs-card"><h4>Upload an application</h4><div class="gs-sub">Resume required; a cover letter and extra documents '
            '(portfolio, certificates) improve the picture. A combined resume + cover-letter PDF can go in the resume box.</div></div>')
    with st.form("single"):
        resume = st.file_uploader("Resume / CV (required)", type=DOC_TYPES, key="up_resume")
        c1, c2 = st.columns(2)
        cover = c1.file_uploader("Cover letter (optional)", type=DOC_TYPES, key="up_cover")
        extras = c2.file_uploader("Other documents (optional)", type=DOC_TYPES, accept_multiple_files=True, key="up_extras")
        name = st.text_input("Applicant name (optional — read from the resume if blank)")
        use_llm = consent = False
        if llm_ready():
            use_llm = st.checkbox("Also have Claude read this application (second opinion)")
            consent = st.checkbox("I confirm redacted text (no e-mail, phone, address or name) may be sent to the Anthropic API under our hiring-data policy.")
        go = st.form_submit_button("Evaluate application", type="primary")
    if not go:
        return
    if not resume:
        st.error("Please choose a resume / CV file.")
    elif use_llm and not consent:
        st.error("Tick the privacy confirmation to use Claude. Nothing was sent.")
    else:
        files = [UploadedFile(resume.name, resume.getvalue(), "resume")]
        if cover:
            files.append(UploadedFile(cover.name, cover.getvalue(), "cover"))
        files += [UploadedFile(f.name, f.getvalue(), "other") for f in extras or []]
        try:
            with st.spinner("Reading and scoring… scanned files can take a minute."):
                out = evaluate_files(state.rubric(), files, name, use_llm=use_llm)
        except UploadError as e:
            st.error(str(e))
            return
        uid = store.add(out.data, out.report_md)
        for n in out.notices:
            st.session_state.setdefault("_notices", []).append(n)
        st.session_state["selected"] = uid
        goto("🗂️ Pipeline")


def _bulk_form() -> None:
    st.html('<div class="gs-card"><h4>Import a whole batch</h4><div class="gs-sub">Drop all the files at once — resumes, cover letters, portfolios, in any '
            'naming, or a single ZIP. They are grouped into applicants by content (e-mail, name, file name) and ranked.</div></div>')
    files = st.file_uploader("Application files", type=DOC_TYPES + ["zip"], accept_multiple_files=True, key="batch_files")
    c1, c2, c3 = st.columns(3)
    blind = c1.checkbox("Blind mode (hide names)", help="Applicants appear as IDs (C-0001…) instead of names.")
    use_llm = consent = False
    cap = 40
    if llm_ready():
        use_llm = c2.checkbox("Claude review for promising candidates")
        if use_llm:
            cap = c3.slider("Most candidates sent to Claude", 5, 150, 40)
            consent = st.checkbox("I confirm redacted text may be sent to the Anthropic API under our hiring-data policy.", key="batch_consent")
    if st.button("Run screening", type="primary", disabled=not files):
        if use_llm and not consent:
            st.error("Tick the privacy confirmation to use Claude. Nothing was sent.")
            return
        bar = st.progress(0.0, text="Starting…")
        with tempfile.TemporaryDirectory(prefix="screen_in_") as tin:
            for i, f in enumerate(files):
                (Path(tin) / _clean(f.name, i)).write_bytes(f.getvalue())
            try:
                n = _run_bulk(Path(tin), blind, use_llm, cap, bar)
            except SystemExit as e:
                bar.empty()
                st.error(str(e))
                return
        bar.empty()
        st.success(f"Screened {n} applicants.")
        goto("📊 Dashboard")


# =========================================================================== help
def help_view() -> None:
    st.html('<div class="gs-eyebrow">Guide</div><div class="gs-title">Help, method &amp; privacy</div>')
    st.markdown("""
**What this does.** It reads application files, finds *evidence* (quoted sentences) for each requirement of the job, scores the skill areas
that matter for the role out of 100, and says whether the application **moves forward**, needs **human review**, or **does not move forward**.
Every number can be traced to a quote and a rule.

**Who decides.** You do. The tool reads only the submitted documents, does not verify claims, and keyword evidence can miss people who describe
their work differently. Use the *Needs attention* list and your own judgment.

**How a score is built.**
1. Each skill area has terms with point values. A term earns full points in a real sentence about work, 60 % in a skills list, 70 % when claimed
   only in a cover letter, +15 % when backed by two documents, +25 % when used three or more times.
2. Points map to 1–10 (`1 + 9 × points ÷ target`), are weighted, and summed to 100.
3. No cover letter → the soft-skills area is left out and the rest re-normalized to 100.
4. Must-have checks can cap the result at *Keep on Hold*. The thresholds decide the band.

**Privacy.** Files are processed in memory and discarded; this app has no database. Results live only in your browser session — use **Export** to
keep them. Claude (optional) receives **redacted** text only and only after you confirm. Protect a hosted copy with a password before using real applicant data.

**Fairness.** Name, school, location, photos and employment gaps are not scored. Use *Blind mode* to hide names while you review, and have HR check
eligibility items (work authorization, clearance, location) separately.
""")
