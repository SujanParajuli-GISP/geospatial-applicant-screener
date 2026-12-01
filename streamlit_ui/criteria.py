"""Job-criteria page: role preset, build from a job description / SOW, or pick skill areas."""
from __future__ import annotations

import copy
import re
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml

from geospatial_screener.discover import sha256_file
from geospatial_screener.extract import SUPPORTED, extract_document
from geospatial_screener.jd_profile import SOFT_AREA, build_profile
from geospatial_screener.models import Document

from . import state
from . import charts as C
from .render import esc

DOC_TYPES = sorted(e.lstrip(".") for e in SUPPORTED)


# --------------------------------------------------------------------------- shared bits
def _extract_text(name: str, data: bytes) -> str:
    with tempfile.TemporaryDirectory(prefix="jd_") as tmp:
        p = Path(tmp) / re.sub(r"[^\w.\- ]", "_", Path(name).name)
        p.write_bytes(data)
        d = Document(path=p, rel=name, sha=sha256_file(p), size=len(data), mtime=0)
        extract_document(d, None)
        return d.text


# --------------------------------------------------------------------------- 1. job criteria
def job_page() -> None:
    st.html('<div class="gs-eyebrow">Step 1</div><div class="gs-title">Job criteria</div>'
            '<div class="gs-sub" style="margin-bottom:1rem">Tell the screener what a strong applicant looks like for <b>this</b> job. '
            'Pick a role preset, let it read your job description or Statement of Work, or choose the skill areas yourself.</div>')
    mode = st.radio("How do you want to define the criteria?",
                    ["Role preset", "From a job description / SOW", "Pick skill areas myself"], horizontal=True, key="criteria_mode")
    {"Role preset": _preset_ui, "From a job description / SOW": _jd_ui, "Pick skill areas myself": _custom_ui}[mode]()

    st.divider()
    r = state.rubric()
    st.html(f'''<div class="gs-card"><div class="gs-eyebrow">Active criteria</div>
      <div style="font-size:1.35rem;font-weight:900;margin:.1rem 0">{C.esc(r['job']['title'])}</div>
      <div class="gs-sub" style="margin-bottom:.8rem">{C.esc(st.session_state['criteria_source'])}</div>
      {C.stacked_bar([(d.table_label, d.weight) for d in r.dimensions])}
      <div style="margin-top:.7rem"><b>Must-have checks:</b> {''.join(C.tag(g.get('name', g['id'])) for g in r['gates']) or '<span class="gs-sub">none</span>'}
      &nbsp; <b>Expected experience:</b> ≥ {r['signals']['min_years_expected']} years</div></div>''')
    st.write("")
    _thresholds_ui()
    prof_yaml = yaml.safe_dump(state.profile(), sort_keys=False, allow_unicode=True)
    st.download_button("⬇ Download these criteria (YAML)", prof_yaml, file_name="criteria_profile.yaml", mime="text/yaml",
                       help="Keep it with your shortlist as the record of what you screened for; reuse it with the command line (--config).")
    with st.expander("See every term and point value in the active criteria"):
        for d in r.dimensions:
            st.markdown(f"**{d.table_label}** — weight {d.weight:g}%, {d.target_points:g} evidence points = 10/10")
            st.caption(", ".join(f"{t.label} ({t.points:g})" for t in sorted(d.terms, key=lambda t: -t.points)))


def _preset_ui() -> None:
    profs = state.presets()
    ids = [p["id"] for p in profs]
    cur = st.session_state.get("profile", {}).get("profile", state.DEFAULT_PRESET)
    labels = {p["id"]: f"{p['category']} — {p['title']}" for p in profs}
    pid = st.selectbox("Role", ids, index=ids.index(cur) if cur in ids else 0, format_func=labels.get)
    p = next(x for x in profs if x["id"] == pid)
    st.caption(p["description"])
    prof = state.preset_profile(pid)
    st.dataframe(pd.DataFrame([{"Skill area": state.library()["areas"][a["id"]]["table_label"], "Weight": a["weight"]} for a in prof["areas"]]),
                 hide_index=True, width="stretch")
    if st.button("Use this role", type="primary"):
        state.set_profile(prof, f"Role preset: {p['title']}")
        st.rerun()


def _jd_ui() -> None:
    lib = state.library()
    up = st.file_uploader("Upload the job description (txt, pdf, docx) — or paste it below", type=["txt", "pdf", "docx", "doc", "md"])
    text = st.text_area("Job description / Statement of Work", height=260, key="jd_text",
                        placeholder="Paste the full posting, including Responsibilities and Required / Preferred qualifications…")
    if up is not None:
        extracted = _extract_text(up.name, up.getvalue())
        if extracted.strip():
            text = extracted
            st.caption(f"Using text from **{esc(up.name)}** ({len(extracted.split()):,} words).")
        else:
            st.warning("No text could be read from that file; paste the text instead.")
    c1, c2, c3 = st.columns(3)
    org = c1.text_input("Employer / organization (never counts as evidence)")
    title = c2.text_input("Job title override (optional)")
    years = c3.number_input("Minimum years of experience (0 = detect)", min_value=0, max_value=30, value=0)
    if st.button("Analyze job description", type="primary"):
        try:
            prof, an = build_profile(text, lib, title=title or None, organization=org, min_years=years or None)
            st.session_state["jd"] = {"profile": prof, "analysis": an, "text": text}
        except ValueError as e:
            st.session_state.pop("jd", None)
            st.error(str(e))
    jd = st.session_state.get("jd")
    if not jd:
        return
    an, prof = jd["analysis"], jd["profile"]
    st.success(f"Detected role: **{an['title']}** · experience ≥ {an['years']} years")
    st.markdown("##### Skill areas detected — review and adjust")
    st.caption("*Evidence* = how strongly the posting asks for it (required lines count more than preferred ones). "
               "Tick the areas to score and set their weights; weights are rescaled to total 100.")
    rows = []
    chosen = {a["id"]: a["weight"] for a in prof["areas"]}
    for a in an["areas"]:
        rows.append({"Use": a["id"] in chosen, "Skill area": a["label"], "Evidence": a["score"],
                     "Weight": chosen.get(a["id"], 5), "Found in the posting": ", ".join(t for t, _, _ in a["terms"][:5]), "id": a["id"]})
    if SOFT_AREA not in {r_["id"] for r_ in rows}:
        rows.append({"Use": True, "Skill area": lib["areas"][SOFT_AREA]["table_label"], "Evidence": 0.0, "Weight": chosen.get(SOFT_AREA, 10),
                     "Found in the posting": "", "id": SOFT_AREA})
    edited = st.data_editor(pd.DataFrame(rows), hide_index=True, width="stretch", key="jd_editor",
                            disabled=["Skill area", "Evidence", "Found in the posting", "id"],
                            column_config={"id": None, "Weight": st.column_config.NumberColumn(min_value=1, max_value=100, step=1)})
    gate_names = {g: v["name"] for g, v in lib["gates"].items()}
    st.markdown("##### Must-have checks")
    for g in an["gate_options"]:
        st.caption(f"• {g['name']} — {g['reason']}")
    gates = st.multiselect("Require evidence of…", list(gate_names), default=an["gates"], format_func=gate_names.get,
                           help="A failed check caps the recommendation at 'Keep on Hold'.")
    st.markdown("##### Job-specific keywords (not in the standard library)")
    picked = st.multiselect("Suggested from the posting", an["suggested_terms"], help="Review: suggestions can include names that are not skills.")
    extra = st.text_input("Add more (comma-separated)", placeholder="e.g. Bentley Map, Hexagon GeoMedia")
    kw = picked + [k.strip() for k in extra.split(",") if k.strip()]
    kw_weight = st.slider("Weight of job-specific keywords", 5, 30, 10) if kw else 0
    if st.button("Apply these criteria", type="primary"):
        use = edited[edited["Use"]]
        if use.empty:
            st.error("Select at least one skill area.")
            return
        final = copy.deepcopy(prof)
        final["areas"] = [{"id": r_["id"], "weight": float(r_["Weight"])} for _, r_ in use.iterrows()]
        final["gates"] = gates
        final["signals"] = {"min_years_expected": an["years"]}
        final.pop("custom_areas", None)
        if kw:
            tot = sum(a["weight"] for a in final["areas"])
            scale = (100 - kw_weight) / tot
            for a in final["areas"]:
                a["weight"] = round(a["weight"] * scale, 2)
            final["custom_areas"] = {"jd_requirements": {
                "table_label": "Job-Specific Requirements", "label": "Job-Specific Requirements", "weight": kw_weight,
                "target_points": max(6, round(len(kw) * 3 * 0.6)), "sow": "Requirements named in the job description",
                "description": "Evidence of the specific products or skills the posting asks for.",
                "terms": [{"t": k, "p": 3} for k in kw]}}
        try:
            state.set_profile(final, f"Built from job description: {an['title']}")
            st.rerun()
        except ValueError as e:
            st.error(str(e))


def _custom_ui() -> None:
    lib = state.library()
    areas = {k: v["table_label"] for k, v in lib["areas"].items() if k != "environmental_carto"}
    title = st.text_input("Job title", value="Geospatial specialist")
    pick = st.multiselect("Skill areas to score", list(areas), format_func=areas.get,
                          default=["enterprise_gis", "spatial_coding", "stakeholder"])
    if not pick:
        st.info("Choose at least one skill area.")
        return
    df = st.data_editor(pd.DataFrame({"Skill area": [areas[a] for a in pick], "Weight": [round(100 / len(pick))] * len(pick), "id": pick}),
                        hide_index=True, width="stretch", key="custom_editor", disabled=["Skill area", "id"],
                        column_config={"id": None, "Weight": st.column_config.NumberColumn(min_value=1, max_value=100, step=1)})
    gate_names = {g: v["name"] for g, v in lib["gates"].items()}
    gates = st.multiselect("Require evidence of…", list(gate_names), format_func=gate_names.get)
    years = st.number_input("Expected years of experience", 0, 30, 3)
    if st.button("Apply these criteria", type="primary"):
        prof = {"job": {"title": title, "applied_position": title, "seniority_note": "Custom criteria"},
                "areas": [{"id": r_["id"], "weight": float(r_["Weight"])} for _, r_ in df.iterrows()],
                "gates": gates, "signals": {"min_years_expected": int(years)}}
        try:
            state.set_profile(prof, f"Custom skill areas: {title}")
            st.rerun()
        except ValueError as e:
            st.error(str(e))


def _thresholds_ui() -> None:
    r = state.rubric()
    th = r["thresholds"]
    with st.expander("Decision thresholds"):
        c1, c2, c3 = st.columns(3)
        hi = c1.number_input("Highly Recommend ≥", 1, 100, int(th["highly_recommend"]))
        rc = c2.number_input("Recommend ≥ (moves forward)", 1, 100, int(th["recommend"]))
        hd = c3.number_input("Keep on Hold ≥ (below = does not move)", 0, 99, int(th["hold"]))
        if (hi, rc, hd) != (th["highly_recommend"], th["recommend"], th["hold"]):
            if not hi > rc > hd:
                st.error("Thresholds must satisfy Highly > Recommend > Hold.")
            elif st.button("Apply thresholds"):
                prof = copy.deepcopy(state.profile())
                prof["thresholds"] = {"highly_recommend": hi, "recommend": rc, "hold": hd}
                state.set_profile(prof, st.session_state["criteria_source"] + " (thresholds adjusted)")
                st.rerun()
        st.caption("Calibrate on a few applicants you already know: if strong people land in 'Review', lower Recommend; "
                   "if too many move forward, raise it.")
