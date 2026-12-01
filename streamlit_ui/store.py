"""In-session applicant store (no server-side persistence) plus CSV/Excel/ZIP export builders."""
from __future__ import annotations

import io
import json
import uuid
import zipfile
from datetime import datetime

import pandas as pd
import streamlit as st

from geospatial_screener.report import candidate_markdown, scrub

KEY = "applicants"
REVIEW_KEY = "review_items"


def all_applicants() -> list[dict]:
    return st.session_state.setdefault(KEY, [])


def add(data: dict, md: str, source: str = "single") -> str:
    uid = uuid.uuid4().hex[:8]
    d = data["decision"]
    all_applicants().append({"uid": uid, "name": data["candidate"]["name"], "score": d["score"], "decision": d["key"],
                             "recommendation": d["recommendation"], "data": data, "md": md, "source": source,
                             "added": datetime.now().strftime("%b %d, %H:%M")})
    return uid


def add_run_results(results, rubric, blind: bool, review: list) -> int:
    """Convert pipeline results (Candidate, Evaluation) into stored applicants."""
    from geospatial_screener.serialize import evaluation_to_dict
    n = 0
    for cand, ev in results:
        data = evaluation_to_dict(cand, ev, rubric)
        md = candidate_markdown(cand, ev, rubric, blind)
        if blind:
            data = json.loads(scrub(json.dumps(data), cand))
            data["candidate"]["name"] = cand.id
        add(data, md, source="bulk")
        n += 1
    st.session_state[REVIEW_KEY] = review
    return n


def get(uid: str | None) -> dict | None:
    return next((a for a in all_applicants() if a["uid"] == uid), None)


def clear() -> None:
    for k in (KEY, REVIEW_KEY, "selected"):
        st.session_state.pop(k, None)


def ranked() -> list[dict]:
    return sorted(all_applicants(), key=lambda a: (-a["score"], a["name"].lower()))


def counts() -> dict:
    c = {"advance": 0, "review": 0, "decline": 0}
    for a in all_applicants():
        c[a["decision"]] += 1
    scores = [a["score"] for a in all_applicants()]
    c.update(total=len(scores), avg=sum(scores) / len(scores) if scores else 0, top=max(scores) if scores else 0)
    return c


def dataframe() -> pd.DataFrame:
    rows = []
    for i, a in enumerate(ranked(), 1):
        d, s = a["data"], a["data"]["signals"]
        row = {"Rank": i, "Name": a["name"], "Score": a["score"], "Decision": {"advance": "Moves forward", "review": "Needs review",
                                                                                 "decline": "Does not move forward"}[a["decision"]],
               "Recommendation": a["recommendation"], "Engine": d["meta"]["engine"]}
        for x in d["dimensions"]:
            row[x["label"]] = x["raw"]
        row.update({"Years (stated)": s["years_stated"], "Career span (est.)": s["career_span"], "Leadership lines": s["leadership_hits"],
                    "Cover letter": "yes" if d["candidate"]["has_cover"] else "NO",
                    "Must-haves failed": "; ".join(g["name"] for g in d["gates"] if not g["passed"]),
                    "Flags": " | ".join(d["flags"])[:300],
                    "Top strength": d["narrative"]["strengths"][0][0] if d["narrative"]["strengths"] else "",
                    "Key gap": d["narrative"]["gaps"][0][0] if d["narrative"]["gaps"] else ""})
        rows.append(row)
    return pd.DataFrame(rows)


def csv_bytes() -> bytes:
    return dataframe().to_csv(index=False).encode("utf-8-sig")


def excel_bytes() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xl:
        dataframe().to_excel(xl, sheet_name="Ranked", index=False)
        rev = st.session_state.get(REVIEW_KEY) or []
        pd.DataFrame(rev, columns=["ID", "Name", "Category", "Detail"]).to_excel(xl, sheet_name="Needs Review", index=False)
        for ws in xl.book.worksheets:
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = min(48, max(10, max(len(str(c.value)) if c.value is not None else 0 for c in col[:60]) + 2))
                ws.column_dimensions[col[0].column_letter].width = width
    return buf.getvalue()


def reports_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, a in enumerate(ranked(), 1):
            safe = "".join(c if c.isalnum() else "_" for c in a["name"])[:40] or a["uid"]
            z.writestr(f"{i:03d}_{safe}.md", a["md"])
    return buf.getvalue()
