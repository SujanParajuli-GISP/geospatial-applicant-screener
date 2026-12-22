"""Job-seeker pages: dashboard, resume check, learning plan.

A job seeker sees the same evidence-based score an employer's screen would compute, framed as "where do I stand and what do I do next".
Resume text is never stored. Only scores, missing rubric skills and ticked learning items are saved - and only if the user asks.
"""
from __future__ import annotations

import copy

import streamlit as st

from geospatial_screener import accounts as acc
from geospatial_screener import learning as L
from geospatial_screener.config import rubric_from_profile
from geospatial_screener.jd_profile import build_profile
from geospatial_screener.single import UploadedFile, UploadError, evaluate_files

from . import charts as C
from . import state
from .theme import AMBER, CORAL, INK, MINT, MUTED, SKY, VIOLET
from .views import DOC_TYPES

DASH, CHECK, LEARN = "🏠 My dashboard", "📄 Check my resume", "📚 Learning plan"
KIND_ICON = {"course": "🎓", "notebook": "📓", "tutorial": "🧭", "docs": "📖", "book": "📚", "data": "🗺️", "tool": "🛠️", "repo": "💻", "project": "🚀"}
STANDING_COLOR = {"strong": MINT, "possible": AMBER, "building": CORAL}
LEVEL_NAME = {"strong": "Strong", "developing": "Developing", "gap": "Gap"}
LEVEL_TAG = {"strong": "tag-good", "developing": "tag-weak", "gap": "tag-bad"}
TH = {"recommend": 70, "hold": 50}


def goto(page: str) -> None:
    st.session_state["_goto"] = page
    st.rerun()


def _uid() -> int:
    return st.session_state["user"]["id"]


def _profile_id_for_title(title: str) -> str | None:
    return next((p["id"] for p in state.presets() if p["title"] == title), None)


def _latest() -> dict | None:
    """The result from this session, else the most recent saved one (scores only)."""
    r = st.session_state.get("app_result")
    if r:
        return r
    rows = acc.list_assessments(_uid())
    if not rows:
        return None
    a = rows[0]
    gaps = a["areas"]
    return {"role_title": a["role_title"], "profile_id": _profile_id_for_title(a["role_title"]), "score": a["score"],
            "standing": L.standing(a["score"], TH), "gaps": gaps, "tips": [], "data": None, "saved": True, "date": a["created_at"][:10]}


def _hero(title: str, text: str) -> str:
    return (f'<div class="gs-hero"><i class="s1"></i><i class="s2"></i><i class="s3"></i><i class="s4"></i><i class="s5"></i>'
            f'<div class="gs-eyebrow">For job seekers</div><h1>{title}</h1><p>{text}</p></div>')


# --------------------------------------------------------------------------------------------------- dashboard
def dashboard_view() -> None:
    user = st.session_state["user"]
    rows = acc.list_assessments(_uid())
    done = acc.get_progress(_uid())
    cur = _latest()
    first = user["name"].split()[0]
    if not cur:
        st.html(_hero(f"Welcome, {C.esc(first)}.<br>Know where you stand.",
                      "Upload your resume, pick the geospatial role you want, and see your match score, the skills to build next, "
                      "and the tutorials, notebooks and videos to build them."))
        c1, c2, c3 = st.columns(3)
        for col, icon, t, d in ((c1, "📄", "1 · Check your resume", "Choose a role (GIS analyst, remote sensing, LiDAR, web GIS…) or paste a job posting."),
                                (c2, "🎯", "2 · See your gaps", "A score per skill area, with the exact skills your resume does not yet show."),
                                (c3, "📚", "3 · Follow your plan", "Ordered learning links and career paths - tick items off as you finish.")):
            col.html(f'<div class="gs-card" style="min-height:150px"><div style="font-size:1.8rem">{icon}</div><h4>{t}</h4><div class="gs-sub">{d}</div></div>')
        if st.button("Check my resume", type="primary"):
            goto(CHECK)
        return

    st.html(f'<div class="gs-eyebrow">My dashboard</div><div class="gs-title">Hi {C.esc(first)} - here is where you stand</div>'
            f'<div class="gs-sub" style="margin-bottom:1rem">Latest check: <b>{C.esc(cur["role_title"])}</b></div>')
    scores = [r["score"] for r in reversed(rows)]
    k = st.columns(4)
    for col, (ic, v, lab, bg, fg) in zip(k, [("🎯", f"{cur['score']:.0f}", "Latest match score", "#e6f4ef", VIOLET),
                                              ("🏆", f"{max(scores + [cur['score']]):.0f}", "Best score", "#e8f0ff", SKY),
                                              ("📄", len(rows) or 1, "Checks run", "#fff3dc", AMBER),
                                              ("✅", len(done), "Learning items done", "#e3f8f0", MINT)]):
        col.html(C.kpi(ic, v, lab, bg, fg))
    st.write("")
    left, right = st.columns([6, 5])
    with left:
        stand = cur["standing"]
        st.html(f'<div class="gs-card"><div class="gs-cardhead">Your standing</div><div style="display:flex;gap:1.2rem;align-items:center">'
                f'{C.ring(cur["score"], STANDING_COLOR[stand["key"]], 120)}<div><div style="font-size:1.3rem;font-weight:900">{C.esc(stand["label"])}</div>'
                f'<div class="gs-sub">{C.esc(stand["text"])}</div></div></div></div>')
        st.write("")
        if scores:
            st.html(f'<div class="gs-card"><div class="gs-cardhead">Score over time</div>{C.trend(scores)}'
                    f'<div class="gs-sub">Run a new check after you improve your resume to see progress.</div></div>')
    with right:
        plan = L.plan_from_gaps(cur["gaps"], cur.get("profile_id"))
        st.html('<div class="gs-card"><div class="gs-cardhead">Your next steps</div>' + ("".join(
            f'<div class="gs-step"><div class="no">{i}</div><div><b>{C.esc(f["label"])}</b><div class="gs-sub">{f["pct"]:.0f}% of the target · '
            f'start with: {C.esc(f["resources"][0]["title"]) if f["resources"] else "see the learning plan"}</div></div></div>'
            for i, f in enumerate(plan["focus"][:3], 1)) or "<div class='gs-sub'>No gaps - every area is in the strong range. Keep adding evidence of recent work.</div>") + "</div>")
        c1, c2 = st.columns(2)
        if c1.button("Open learning plan", type="primary", width="stretch"):
            goto(LEARN)
        if c2.button("Check another resume", width="stretch"):
            goto(CHECK)


# --------------------------------------------------------------------------------------------------- resume check
def _target_rubric():
    mode = st.radio("Target role", ["Pick a role", "Paste a job posting"], horizontal=True, key="app_target_mode")
    if mode == "Pick a role":
        presets = state.presets()
        cats = sorted({p["category"] for p in presets})
        cat = st.selectbox("Specialty", ["All"] + cats, key="app_cat")
        pool = [p for p in presets if cat == "All" or p["category"] == cat]
        pick = st.selectbox("Role", pool, format_func=lambda p: p["title"], key="app_role")
        st.caption(pick["description"])
        prof = state.preset_profile(pick["id"])
        return prof, pick["id"], prof["job"]["title"]
    text = st.text_area("Paste the job posting or Statement of Work", height=200, key="app_jd",
                        placeholder="Paste the full text: responsibilities, required and preferred qualifications…")
    if len(text.split()) < 15:
        return None, None, None
    try:
        prof, an = build_profile(text, state.library())
    except ValueError as e:
        st.error(str(e))
        return None, None, None
    st.success(f"Detected role: **{an['title']}** · {len(an['areas'])} skill areas found in the posting")
    return prof, None, an["title"]


def check_view() -> None:
    st.html('<div class="gs-eyebrow">Resume check</div><div class="gs-title">How does my resume match this role?</div>'
            '<div class="gs-sub" style="margin-bottom:1rem">The same evidence-based scoring employers use - but with advice on what to do about it.</div>')
    left, right = st.columns([5, 6], gap="large")
    with left:
        st.html('<div class="gs-card head-only"><div class="gs-cardhead">1 · Choose the role</div></div>')
        prof, profile_id, role_title = _target_rubric()
    with right:
        st.html('<div class="gs-card head-only"><div class="gs-cardhead">2 · Add your documents</div></div>')
        resume = st.file_uploader("Resume / CV (required)", type=DOC_TYPES, key="app_resume")
        c1, c2 = st.columns(2)
        cover = c1.file_uploader("Cover letter (optional)", type=DOC_TYPES, key="app_cover")
        extras = c2.file_uploader("Portfolio / certificates (optional)", type=DOC_TYPES, accept_multiple_files=True, key="app_extras")
        ok = st.checkbox("I understand my files are read in memory to compute this score and are **not stored**.", key="app_ok")
        go = st.button("Check my resume", type="primary", disabled=not (ok and resume and prof), width="stretch")
        if not prof:
            st.caption("Choose a role (or paste a posting of 15+ words) to continue.")
    if go:
        try:
            with st.spinner("Reading your documents and scoring…"):
                rubric = rubric_from_profile(copy.deepcopy(prof), state.library(), source=f"Job seeker check: {role_title}")
                files = [UploadedFile(resume.name, resume.getvalue(), "resume")]
                if cover:
                    files.append(UploadedFile(cover.name, cover.getvalue(), "cover"))
                files += [UploadedFile(f.name, f.getvalue(), "other") for f in extras or []]
                out = evaluate_files(rubric, files, st.session_state["user"]["name"])
        except (UploadError, ValueError) as e:
            st.error(str(e))
            return
        d = out.data
        gaps = L.gap_report(d)
        st.session_state["app_result"] = {"role_title": role_title, "profile_id": profile_id, "score": d["decision"]["score"],
                                          "standing": L.standing(d["decision"]["score"], d["thresholds"]), "gaps": gaps,
                                          "tips": L.resume_tips(d), "data": d, "saved": False, "notices": out.notices}
        st.rerun()
    res = st.session_state.get("app_result")
    if res:
        st.divider()
        _result(res)


def _result(res: dict) -> None:
    d, stand = res["data"], res["standing"]
    gaps = res["gaps"]
    color = STANDING_COLOR[stand["key"]]
    for n in res.get("notices", []):
        st.warning(n)
    left, right = st.columns([6, 5])
    with left:
        st.html(f'<div class="gs-detail-hero"><div class="gs-eyebrow">{C.esc(res["role_title"])}</div>'
                f'<div style="display:flex;gap:1.4rem;align-items:center;margin-top:.5rem">{C.ring(res["score"], color, 150)}'
                f'<div><div style="font-size:1.7rem;font-weight:900;color:{color}">{C.esc(stand["label"])}</div>'
                f'<div style="margin:.3rem 0 .6rem">{C.esc(stand["text"])}</div>'
                f'{C.scale(res["score"], TH["hold"], TH["recommend"], 85)}</div></div></div>')
        if not res.get("saved"):
            if st.button("💾 Save these scores to my tracker", help="Stores scores and missing skills only - never your resume text."):
                acc.save_assessment(_uid(), res["role_title"], res["score"], stand["key"], L.slim_gaps(gaps))
                res["saved"] = True
                st.rerun()
        else:
            st.caption("✓ Saved to your tracker (scores only).")
    with right:
        if len(gaps) >= 3:
            st.html(f'<div class="gs-card"><h4>Your skill profile</h4>{C.radar([g["label"] for g in gaps], [g["pct"] for g in gaps], color, vmax=100)}</div>')

    t1, t2, t3 = st.tabs(["Where you stand", "Improve your resume", "Learning plan"])
    with t1:
        rows = "".join(C.dim_bar_row(g["label"], g["weight"], max(1.0, g["raw"])) for g in gaps)
        st.html(f'<div class="gs-card"><h4>Scores by skill area <span class="gs-sub" style="font-weight:700">weight · score</span></h4>{rows}</div>')
        strong = [g for g in gaps if g["level"] == "strong"]
        st.write("")
        st.html('<div class="gs-card"><h4>Your strengths</h4>' + (" ".join(C.tag(g["label"], "tag-good") for g in strong)
                if strong else '<span class="gs-sub">No area is in the strong range yet - the plan shows where to start.</span>') + "</div>")
    with t2:
        tips = res["tips"]
        st.html('<div class="gs-card"><h4>Fix these first</h4>' + ("".join(f'<div class="gs-step"><div class="no">{i}</div><div>{_md_bold(t)}</div></div>'
                for i, t in enumerate(tips, 1)) or '<div class="gs-sub">Nothing urgent found.</div>') + "</div>")
        st.write("")
        for g in gaps:
            body = ""
            if g["shown"]:
                body += "<div><span class='gs-sub'>Shown:</span> " + " ".join(C.tag(t, "tag-good") for t in g["shown"]) + "</div>"
            if g["listed_only"]:
                body += "<div><span class='gs-sub'>Listed but not shown in use:</span> " + " ".join(C.tag(t, "tag-weak") for t in g["listed_only"]) + "</div>"
            if g["missing"]:
                body += "<div><span class='gs-sub'>Not found:</span> " + " ".join(C.tag(t, "tag-bad") for t in g["missing"]) + "</div>"
            st.html(f'<div class="gs-card" style="margin-bottom:.6rem"><h4>{C.esc(g["label"])} {C.pill(LEVEL_NAME[g["level"]], {"strong":"advance","developing":"review","gap":"decline"}[g["level"]])}</h4>{body}</div>')
        st.caption("Only add a skill to your resume if you really have it. Employers check - and your interview will too.")
    with t3:
        _plan_view(L.plan_from_gaps(gaps, res.get("profile_id"), tips), ctx="chk")


def _md_bold(t: str) -> str:
    """Tips use **bold** and *italics* markers; convert safely after escaping."""
    import re
    s = C.esc(t)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)


# --------------------------------------------------------------------------------------------------- learning
def _toggle(item_id: str, key: str) -> None:
    acc.set_progress(_uid(), item_id, bool(st.session_state.get(key)))


def _resource_row(r: dict, done: set[str], ctx: str) -> None:
    c0, c1, c2 = st.columns([0.6, 7.4, 2.2], vertical_alignment="center")
    key = f"done_{ctx}_{r['id']}"
    c0.checkbox("done", value=r["id"] in done, key=key, on_change=_toggle, args=(r["id"], key), label_visibility="collapsed", help="Mark as done")
    meta = (f'<span class="gs-lvl gs-lvl-{C.esc(r["level"])}">{C.esc(r["level"])}</span>' + C.esc(r["source"]) +
            (f' · <b>{C.esc(r["availability"])}</b>' if r.get("availability") else ""))
    c1.html(f'<div class="gs-res" style="margin:0"><div class="k">{KIND_ICON.get(r["kind"], "🔗")}</div><div><div class="t"><b>{C.esc(r["title"])}</b></div>'
            f'<div class="d">{C.esc(r["blurb"])}</div><div class="d">{meta}</div></div></div>')
    c2.link_button("Open ↗", r["url"], width="stretch")
    if r.get("colab"):
        c2.link_button("Colab ↗", r["colab"], width="stretch")


def _plan_view(plan: dict, ctx: str) -> None:
    done = acc.get_progress(_uid())
    if not plan["focus"]:
        st.success("Every area is in the strong range. Keep your resume current, add recent projects, and consider a portfolio or advanced path below.")
    for f in plan["focus"]:
        miss = " ".join(C.tag(t, "tag-bad") for t in f.get("missing", [])[:6])
        st.html(f'<div class="gs-card" style="margin-top:.8rem"><div class="gs-cardhead">{C.esc(f["label"])} · {f["pct"]:.0f}% of target · weight {f["weight"]:g}%</div>'
                + (f'<div class="gs-sub">Skills to show: {miss}</div>' if miss else "") + "</div>")
        if not f["resources"]:
            st.caption("No catalog items for this area yet - use the video search below.")
        for r in f["resources"]:
            _resource_row(r, done, f"{ctx}_{f['key']}")
        v1, v2 = st.columns([3, 5], vertical_alignment="center")
        v1.link_button(f"▶ Search YouTube: {f['video']['query'][:38]}", f["video"]["url"], width="stretch")
        if f["channels"]:
            v2.caption("Channels: " + " · ".join(f"[{c['name']}]({c['url']})" for c in f["channels"]))
    if plan["path"]:
        st.info(f"Suggested career path for this role: **{plan['path']['title']}** - see the *Career paths* tab on the Learning plan page.")


def learning_view() -> None:
    st.html('<div class="gs-eyebrow">Learn</div><div class="gs-title">Learning plan</div>'
            '<div class="gs-sub" style="margin-bottom:1rem">Resources are curated from Sujan Parajuli\'s Resources and Projects pages and GitHub, '
            'the Geospatial Skills Catalog (isaac.earth) for modern cloud-native tooling, and career-path structure modelled on Spatial Thoughts. Videos are YouTube search links - review before you rely on them.</div>')
    t1, t2, t3, t4 = st.tabs(["My plan", "Career paths", "Videos & channels", "My progress"])
    cur = _latest()
    with t1:
        if not cur:
            st.info("Run a resume check first and your personal plan appears here.")
            if st.button("Check my resume", type="primary", key="lp_go"):
                goto(CHECK)
        else:
            st.caption(f"Based on your check for **{cur['role_title']}**" + (f" ({cur['date']})" if cur.get("date") else ""))
            _plan_view(L.plan_from_gaps(cur["gaps"], cur.get("profile_id"), cur.get("tips")), ctx="lp")
    with t2:
        _paths_tab(cur)
    with t3:
        _videos_tab(cur)
    with t4:
        _progress_tab()


def _paths_tab(cur) -> None:
    cat = L.catalog()
    paths = cat["paths"]
    default = next((i for i, p in enumerate(paths) if cur and cur.get("profile_id") in p["profiles"]), 0)
    path = st.selectbox("Career path", paths, index=default, format_func=lambda p: p["title"], key="path_sel")
    done = acc.get_progress(_uid())
    steps = L.path_steps(path)
    n_done = sum(1 for s in steps if s["id"] in done)
    c1, c2 = st.columns([2, 7])
    c1.html(C.ring(100 * n_done / len(steps), VIOLET, 120, label="% done"))
    with c2:
        st.markdown(f"**{path['title']}** - {path['summary']}")
        chips = " ".join(C.tag(f"{k.title() if k != 'ai' else 'AI'}: {v}", {"High": "tag-good", "Moderate": "tag-weak", "Light": ""}[v])
                         for k, v in path["pillars"].items())
        st.html(f'<div class="gs-sub" style="margin-bottom:.3rem">Essential skills this path builds</div>{chips}')
        with st.expander("What do these three skills mean?"):
            for k, v in cat["pillars"].items():
                st.markdown(f"- **{k.title() if k != 'ai' else 'AI'}** - {v}")
    for i, s in enumerate(steps, 1):
        st.html(f'<div class="gs-sub" style="margin:.5rem 0 -.2rem;font-weight:900">Step {i}</div>')
        _resource_row(s, done, f"path_{path['id']}")


def _videos_tab(cur) -> None:
    cat = L.catalog()
    lib = state.library()["areas"]
    labels = {k: v["label"] for k, v in lib.items()}
    default = [g["key"] for g in L.plan_from_gaps(cur["gaps"])["focus"][:3]] if cur else ["spatial_coding", "remote_sensing"]
    sel = st.multiselect("Skill areas", list(labels), default=[d for d in default if d in labels], format_func=labels.get, key="vid_areas")
    for a in sel:
        v = L.video_search_for_area(a, labels[a])
        ch = L.channels_for_area(a, 4)
        c1, c2 = st.columns([4, 6], vertical_alignment="center")
        c1.link_button(f"▶ {labels[a]}", v["url"], width="stretch")
        c2.caption("Channels: " + (" · ".join(f"[{c['name']}]({c['url']})" for c in ch) or "-"))
    st.markdown("##### YouTube channels from Sujan's Resources page")
    st.html(C.table(["Channel", "Good for"], [[C.Raw(f'<b>{C.esc(c["name"])}</b>'), ", ".join(labels.get(a, a) for a in c["areas"][:4])] for c in cat["channels"]]))
    for c in cat["channels"]:
        pass
    cols = st.columns(3)
    for i, c in enumerate(cat["channels"]):
        cols[i % 3].link_button(c["name"], c["url"], width="stretch")


def _progress_tab() -> None:
    rows = acc.list_assessments(_uid())
    done = acc.get_progress(_uid())
    cat = L.catalog()
    st.metric("Learning items completed", len(done))
    if done:
        names = [cat["by_id"][i]["title"] for i in sorted(done) if i in cat["by_id"]]
        st.html(C.table(["Completed"], [[n] for n in names]))
    st.markdown("##### Saved resume checks")
    if not rows:
        st.caption("Nothing saved yet. After a resume check, choose *Save these scores to my tracker*.")
        return
    st.html(C.trend([r["score"] for r in reversed(rows)]))
    st.html(C.table(["Date", "Role", "Score", "Standing"],
                    [[r["created_at"][:10], r["role_title"], f"{r['score']:.0f}", L.standing(r["score"], TH)["label"]] for r in rows]))
