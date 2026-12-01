"""Assemble documents into candidates.

Identity evidence, strongest first:
  folder hint / e-mail / phone  -> high
  same person name in content   -> high/medium
  similar file name             -> medium
  name mentioned in a document  -> medium
  upload-timestamp proximity    -> low (always flagged for human verification)
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from itertools import combinations

from .models import CORE_TYPES, COVER_TYPES, RESUME_TYPES, Candidate, Document

CONF = {"high": 3, "medium": 2, "low": 1}
CONF_NAME = {3: "high", 2: "medium", 1: "low"}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\d)")

NOT_NAME_WORDS = {
    "resume", "curriculum", "vitae", "cv", "gis", "analyst", "specialist", "university", "college", "page", "phone",
    "email", "address", "objective", "summary", "profile", "contact", "education", "experience", "skills",
    "geospatial", "developer", "technician", "engineer", "scientist", "manager", "coordinator", "consultant",
    "cover", "letter", "dear", "hiring", "ocean", "associates", "inc", "llc", "noaa", "nmfs", "support",
    "geographic", "information", "system", "systems", "technical", "professional", "certificate", "references",
    "present", "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
    "november", "december", "linkedin", "github", "remote", "virginia", "maryland", "california", "texas", "florida",
    "street", "avenue", "road", "drive", "lane", "suite", "apt", "the", "and", "for", "of", "to", "in", "at", "with",
    "date", "re", "subject", "application", "position", "senior", "junior", "intern", "internship", "department",
    "science", "sciences", "environmental", "marine", "data", "research", "project", "projects", "work", "history",
    "summary", "qualifications", "highlights", "core", "competencies", "software", "tools", "languages", "awards", "master", "masters", "bachelor", "bachelors", "degree", "doctor",
    "phd", "associate", "certified", "certification", "licensed", "analysis", "analytics", "mapping", "maps", "spatial",
    "remote", "sensing", "science", "geography", "geoinformatics", "hiring", "manager", "team", "dynamic", "results", "oriented",
}
FILE_NOISE = {
    "resume", "cv", "cover", "letter", "coverletter", "ocean", "associates", "oai", "inc", "gis", "support", "geographic",
    "information", "system", "systems", "nmfs", "opr", "noaa", "application", "applicant", "final", "updated", "update",
    "new", "latest", "master", "docx", "pdf", "doc", "copy", "the", "and", "for", "of", "to", "my", "job", "position",
    "specialist", "analyst", "technician", "remote", "and", "references", "reference", "transcript", "portfolio",
    "sample", "work", "profile", "word", "version", "ver", "draft", "repaired", "download", "scan", "scanned", "cl",
    "geospatial", "developer", "data", "scientist", "manager", "org", "com", "gispm", "pathway", "base", "main", "ocean",
    "sept", "september", "august", "july", "june", "may", "april", "march", "february", "january", "october", "november",
    "december", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "oct", "nov", "dec", "letterhead", "oa", "dr", "mr",
    "ms", "mrs", "gissystem", "gissupport", "geoinfosystem", "geoinfo", "oaigis", "nmfsopr", "oceanassociates",
}


# --------------------------------------------------------------------------- identity extraction
def _head(text: str, n: int = 1500) -> str:
    return text[:n]


def extract_identity(doc: Document) -> None:
    """Fill doc.emails / doc.phones / doc.name_guess from the top (and signature) of the document."""
    text = doc.text
    if not text or doc.doc_type in ("reference", "credential", "article", "transcript"):
        return
    zone = _head(text) + "\n" + text[-500:] if doc.doc_type in COVER_TYPES else _head(text)
    doc.emails = sorted({e.lower() for e in EMAIL_RE.findall(zone) if not re.search(r"noreply|no-reply|example\.", e, re.I)})
    phones = set()
    for m in PHONE_RE.findall(zone):
        digits = re.sub(r"\D", "", m)[-10:]
        if len(digits) == 10 and digits[0] not in "01" and len(set(digits)) > 3:
            phones.add(digits)
    doc.phones = sorted(phones)
    doc.name_guess = name_from_text(text, doc.doc_type)


def _is_name_line(line: str) -> str | None:
    line = line.replace("\ufffd", "").strip(" \t|•-–—,:;")
    line = re.sub(r"\s*[,|]\s*(?:GISP|PMP|PhD|Ph\.D\.?|MS|M\.S\.?|MA|MSc|BS|MBA|CPG|PG|EIT|PE|Dr\.?|CAGS)\b.*$", "", line, flags=re.I)
    line = re.sub(r"^(?:dr|mr|ms|mrs)\.?\s+", "", line, flags=re.I)
    if not (3 <= len(line) <= 45) or any(ch.isdigit() for ch in line) or "@" in line:
        return None
    toks = line.replace(",", " ").split()
    if not (2 <= len(toks) <= 4):
        return None
    for t in toks:
        core = t.strip(".'’-")
        if not re.fullmatch(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ.'’\-]*", t):
            return None
        if core.lower() in NOT_NAME_WORDS:
            return None
        if not (t[0].isupper()):
            return None
    return " ".join(w.capitalize() if w.isupper() or w.islower() else w for w in toks)


def name_from_text(text: str, doc_type: str) -> str | None:
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for line in lines[:8]:
        n = _is_name_line(line)
        if n:
            return n
    # cover-letter signature: the name follows the closing phrase
    tail = lines[-14:]
    for i, line in enumerate(tail):
        if re.match(r"^(sincerely|respectfully|best regards|kind regards|warm regards|regards|yours truly|best|thank you)[,.!]*$", line, re.I):
            for cand in tail[i + 1:i + 4]:
                n = _is_name_line(cand)
                if n:
                    return n
    return None


def filename_tokens(filename: str) -> list[str]:
    stem = re.sub(r"\.(pdf|docx?|txt|odt|rtf)\b", "", filename, flags=re.I)
    stem = re.sub(r"\(\d+\)", " ", stem)
    stem = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem)           # camelCase -> camel Case
    stem = re.sub(r"[_\-\.,'’!\[\]]+", " ", stem)
    stem = re.sub(r"\d+", " ", stem)
    toks = [t.lower() for t in stem.split()]
    return [t for t in toks if t not in FILE_NOISE and len(t) >= 1 and re.fullmatch(r"[a-zà-ÿ]+", t)]


def names_match(a: list[str], b: list[str]) -> bool:
    """Do two token lists plausibly name the same person?"""
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return False
    inter = sa & sb
    long_inter = {t for t in inter if len(t) >= 3}
    if len(long_inter) >= 2:
        return True
    if len(long_inter) == 1:
        tok = next(iter(long_inter))
        if len(tok) < 4:
            return False
        rest_a, rest_b = sa - inter, sb - inter
        # a one-sided abbreviation (D Cobb vs Daniel Cobb) or a single-token key (Cobb)
        if all(len(t) <= 1 for t in rest_a) or all(len(t) <= 1 for t in rest_b):
            return True
        # initial of the other name present (e.g. "m farley" vs "mary farley")
        for t in rest_a:
            if any(len(u) > 1 and u[0] == t[0] and len(t) == 1 for u in rest_b):
                return True
        for t in rest_b:
            if any(len(u) > 1 and u[0] == t[0] and len(t) == 1 for u in rest_a):
                return True
    return False


# --------------------------------------------------------------------------- union-find grouping
SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "phd", "gisp"}


def _ordered(name: str) -> list[str]:
    toks = [t for t in re.split(r"\s+", re.sub(r"[.,]", " ", name.lower())) if t]
    return [t for t in toks if t not in SUFFIXES]


def content_names_match(a: str, b: str) -> bool:
    """Ordered (First [Middle] Last) comparison - stricter than the unordered filename matcher."""
    ta, tb = _ordered(a), _ordered(b)
    if len(ta) < 2 or len(tb) < 2:
        return False
    sa = {p for p in ta[-1].split("-") if len(p) >= 3}
    sb = {p for p in tb[-1].split("-") if len(p) >= 3}
    if not (sa & sb):
        return False
    for x in ta[:-1]:
        for y in tb[:-1]:
            if x[0] == y[0] and (len(x) == 1 or len(y) == 1 or x[:3] == y[:3]):
                return True
    return False


def _flat(name: str) -> list[str]:
    return [t for t in re.split(r"[\s\-]+", re.sub(r"[.,]", " ", name.lower())) if t and t not in SUFFIXES]


class _UF:
    def __init__(self, n: int):
        self.p = list(range(n))
        self.edges: list[tuple[int, int, int, str]] = []

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x


def group_documents(docs: list[Document], time_window: int = 0) -> list[Candidate]:
    """time_window > 0 enables the (unreliable) upload-timestamp fallback; off by default."""
    n = len(docs)
    uf = _UF(n)
    for d in docs:
        extract_identity(d)

    ftoks = {i: filename_tokens(d.filename) for i, d in enumerate(docs)}
    cname = {i: d.name_guess for i, d in enumerate(docs) if d.name_guess}
    # names known per component: ("c", content name) or ("f", filename tokens)
    names: dict[int, list[tuple[str, object]]] = {i: [] for i in range(n)}
    for i in range(n):
        if i in cname:
            names[i].append(("c", cname[i]))
        if ftoks[i] and docs[i].doc_type in ("resume", "packet", "cover_letter") and any(len(t) >= 3 for t in ftoks[i]):
            names[i].append(("f", ftoks[i]))
    refused: list[str] = []

    def conflict(A, B) -> bool:
        ca = [v for k, v in A if k == "c"]
        cb = [v for k, v in B if k == "c"]
        if ca and cb:
            return not any(content_names_match(x, y) for x in ca for y in cb)
        ta = [_flat(v) if k == "c" else v for k, v in A]
        tb = [_flat(v) if k == "c" else v for k, v in B]
        if not ta or not tb:
            return False
        return not any(names_match(x, y) for x in ta for y in tb)

    def link(i: int, j: int, conf: int, why: str, force: bool = False) -> None:
        ra, rb = uf.find(i), uf.find(j)
        if ra == rb:
            return
        if not force and conflict(names[ra], names[rb]):
            refused.append(f"{docs[i].filename} x {docs[j].filename} ({why})")
            return
        uf.edges.append((i, j, conf, why))
        uf.p[rb] = ra
        names[ra] += names[rb]

    # 1. folder hints
    by_hint = defaultdict(list)
    for i, d in enumerate(docs):
        if d.group_hint:
            by_hint[d.group_hint].append(i)
    for hint, idx in by_hint.items():
        for j in idx[1:]:
            link(idx[0], j, 3, f"same folder '{hint}'", force=True)

    # 2. e-mail / phone (ignore contacts seen in many documents: employer addresses, shared referees)
    for attr, label in (("emails", "e-mail"), ("phones", "phone")):
        idx_by_val = defaultdict(list)
        for i, d in enumerate(docs):
            for v in getattr(d, attr):
                idx_by_val[v].append(i)
        for v, idx in idx_by_val.items():
            if 1 < len(idx) <= 4:
                for j in idx[1:]:
                    link(idx[0], j, 3, f"shared {label}")

    # 3. same person name in content (strongest) / 4. similar file name (only when content has no name)
    for i, j in combinations(range(n), 2):
        if uf.find(i) == uf.find(j):
            continue
        if i in cname and j in cname:
            if content_names_match(cname[i], cname[j]):
                link(i, j, 3, "same name in document")
        elif i in cname and ftoks[j]:
            if names_match(_flat(cname[i]), ftoks[j]):
                link(i, j, 2, "name in document matches file name")
        elif j in cname and ftoks[i]:
            if names_match(_flat(cname[j]), ftoks[i]):
                link(i, j, 2, "name in document matches file name")
        elif ftoks[i] and ftoks[j] and names_match(ftoks[i], ftoks[j]):
            link(i, j, 2, "similar file name")

    def components():
        comp = defaultdict(list)
        for i in range(n):
            comp[uf.find(i)].append(i)
        return comp

    def has_type(idx, types):
        return any(docs[i].doc_type in types for i in idx)

    # 5. orphans (no resume): look for a known candidate's full name inside the document text
    comp = components()
    resume_names = {}
    for r, idx in comp.items():
        if has_type(idx, RESUME_TYPES):
            cn = [cname[i] for i in idx if i in cname]
            if cn and len(_ordered(cn[0])) >= 2:
                resume_names[r] = _ordered(cn[0])
    for r, idx in list(comp.items()):
        if has_type(idx, RESUME_TYPES):
            continue
        text = " ".join(docs[i].text[:3000] for i in idx).lower()
        hits = [rr for rr, toks in resume_names.items()
                if toks[0] in text and toks[-1] in text and len(toks[-1]) >= 4]
        if len(hits) == 1:
            link(idx[0], hits[0], 2, "candidate name mentioned in document")

    # 5b. named cover letters -> resumes without an extractable name header, by name appearing in the resume top
    comp = components()
    nameless_resumes = {r: idx for r, idx in comp.items()
                        if has_type(idx, RESUME_TYPES) and not any(i in cname for i in idx) and not has_type(idx, COVER_TYPES)}
    for r, idx in list(comp.items()):
        if has_type(idx, RESUME_TYPES) or uf.find(r) != r:
            continue
        cn = [cname[i] for i in idx if i in cname]
        if not cn or len(_ordered(cn[0])) < 2:
            continue
        toks = _ordered(cn[0])
        hits = []
        for rr, ridx in nameless_resumes.items():
            head = " ".join(docs[i].text[:1200] for i in ridx).lower()
            if toks[0] in head and toks[-1] in head and len(toks[-1]) >= 4:
                hits.append(rr)
        if len(hits) == 1:
            link(idx[0], hits[0], 2, "cover-letter name found at top of resume")

    # 6. optional timestamp proximity (unreliable when files were downloaded in batches)
    if time_window > 0:
        comp = components()
        resume_roots = {r: idx for r, idx in comp.items() if has_type(idx, RESUME_TYPES)}
        for r, idx in comp.items():
            if has_type(idx, RESUME_TYPES):
                continue
            times = [docs[i].mtime for i in idx]
            best, best_gap, ties = None, None, 0
            for rr, ridx in resume_roots.items():
                if uf.find(rr) == uf.find(idx[0]):
                    continue
                gap = min(abs(t - docs[k].mtime) for t in times for k in ridx)
                if gap <= time_window:
                    if best is None or gap < best_gap:
                        best, best_gap, ties = rr, gap, 1
                    elif gap == best_gap:
                        ties += 1
            if best is not None and ties == 1:
                link(idx[0], best, 1, f"uploaded within {int(best_gap)}s of the resume (no name/e-mail match)")

    # build candidates
    comp = components()
    cands: list[Candidate] = []
    for r, idx in comp.items():
        members = [docs[i] for i in idx]
        if not any(d.doc_type in CORE_TYPES for d in members):
            continue                              # transcripts / certificates / articles with no owner found
        edges = [(c, w) for a, b, c, w in uf.edges if uf.find(a) == r]
        conf = CONF_NAME[min(c for c, _ in edges)] if edges else "high"
        reasons = sorted({w for _, w in edges})
        flags = []
        if len(members) == 1 and members[0].doc_type not in RESUME_TYPES:
            conf = "low"
        names_c = Counter(d.name_guess for d in members if d.name_guess and d.doc_type in RESUME_TYPES)
        names_c += Counter(d.name_guess for d in members if d.name_guess and d.doc_type not in RESUME_TYPES)
        if names_c:
            name = names_c.most_common(1)[0][0]
        else:
            ft = next((ftoks[i] for i in idx if ftoks[i]), None)
            name = " ".join(t.capitalize() for t in ft) if ft else f"Unknown ({members[0].filename[:40]})"
        cands.append(Candidate(id="", name=name, docs=sorted(members, key=lambda d: d.rel),
                               grouping_confidence=conf, grouping_reasons=reasons, flags=flags))
    cands.sort(key=lambda c: c.name.lower())
    for k, c in enumerate(cands, 1):
        c.id = f"C-{k:04d}"
        for d in c.docs:
            d.candidate_id = c.id
        if not any(d.doc_type in RESUME_TYPES for d in c.docs):
            c.flags.append("no resume found")
        if c.grouping_confidence == "low":
            c.flags.append("grouping: low confidence - verify files belong together")
    group_documents.refused = refused          # exposed for diagnostics / tests
    return cands
