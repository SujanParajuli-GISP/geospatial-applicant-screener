"""Evaluate the files of ONE applicant (framework-neutral; used by the Flask and Streamlit apps)."""
from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .classify import classify
from .config import Rubric
from .discover import sha256_file
from .extract import SUPPORTED, extract_document
from .grouping import extract_identity, filename_tokens
from .models import RESUME_TYPES, Candidate, Document
from .pipeline import _evaluate_one
from .report import candidate_markdown
from .serialize import evaluation_to_dict

ALLOWED = sorted(SUPPORTED)          # zip files are deliberately not accepted for single uploads


class UploadError(ValueError):
    """A problem the user can fix (shown as a message, not a crash)."""


@dataclass
class UploadedFile:
    name: str
    data: bytes
    slot: str = "resume"            # resume | cover | other


@dataclass
class Outcome:
    name: str
    files: list[str]
    data: dict
    report_md: str
    notices: list[str] = field(default_factory=list)


def _safe_name(original: str) -> str:
    name = Path(original.replace("\\", "/")).name
    return "".join(c if c.isalnum() or c in "._- ()" else "_" for c in name) or "upload"


def _doc_from_bytes(f: UploadedFile, folder: Path, index: int) -> Document:
    original = Path(f.name.replace("\\", "/")).name
    ext = Path(original).suffix.lower()
    if ext not in SUPPORTED:
        raise UploadError(f"“{original}” is a {ext or 'unknown'} file. Supported types: {', '.join(ALLOWED)}")
    if not f.data:
        raise UploadError(f"“{original}” is empty.")
    target = folder / f"{index:02d}_{_safe_name(original)}"
    target.write_bytes(f.data)
    st = target.stat()
    doc = Document(path=target, rel=original, sha=sha256_file(target), size=st.st_size, mtime=st.st_mtime)
    extract_document(doc, cache_dir=None, use_ocr=True)
    doc.path = Path(original)                      # from here on show the applicant's own file name
    guess = classify(doc)
    if f.slot == "resume":
        doc.doc_type = guess if guess in RESUME_TYPES else "resume"
    elif f.slot == "cover":
        doc.doc_type = guess if guess == "packet" else "cover_letter"
    else:
        doc.doc_type = "portfolio" if guess in RESUME_TYPES | {"cover_letter", "other"} else guess
    return doc


def evaluate_files(rubric: Rubric, files: list[UploadedFile], name_override: str = "", use_llm: bool = False,
                   llm_cache: Path | None = None) -> Outcome:
    if not any(f.slot == "resume" for f in files):
        raise UploadError("Please choose a resume / CV file.")
    notices: list[str] = []
    with tempfile.TemporaryDirectory(prefix="screener_") as tmp:        # files are deleted when this block ends
        folder = Path(tmp)
        docs = [_doc_from_bytes(f, folder, i) for i, f in enumerate(files)]

    for d in docs:
        extract_identity(d)
    name = name_override.strip()
    if not name:
        guesses = [d.name_guess for d in docs if d.name_guess and d.doc_type in RESUME_TYPES] or \
                  [d.name_guess for d in docs if d.name_guess]
        if guesses:
            name = guesses[0]
        else:
            toks = filename_tokens(docs[0].filename)
            name = " ".join(t.capitalize() for t in toks) if toks else "Unnamed applicant"

    cand = Candidate(id="WEB", name=name, docs=docs)
    if not any(d.usable for d in docs):
        notices.append("No readable text could be extracted. If the file is a scan or photo, OCR is needed (see the tutorial) "
                       "or upload a text-based copy. The application is placed on hold, not rejected.")

    ev = _evaluate_one(cand, rubric)
    comparison = None
    final = ev
    if use_llm:
        try:
            from .llm import LLMEngine
            engine = LLMEngine(rubric, llm_cache, blind_name=True)
            final = engine.evaluate(cand, ev)
            comparison = {
                "rules_total": ev.total, "llm_total": final.total,
                "rules_recommendation": ev.recommendation, "llm_recommendation": final.recommendation,
                "dims": [{"label": a.label, "rules": a.raw, "llm": b.raw} for a, b in zip(ev.dims, final.dims)],
                "model": rubric["llm"]["model"], "usage": dict(engine.usage),
            }
            if abs(final.total - ev.total) >= rubric["hybrid"]["disagreement_threshold"]:
                final.flags.append(f"engines disagree: rules {ev.total:.1f} vs Claude {final.total:.1f} - review")
        except Exception as e:                               # never lose the rules result
            notices.append(f"The Claude review could not run ({type(e).__name__}: {e}). Showing the rules-based result.")
            final = ev

    data = evaluation_to_dict(cand, final, rubric, comparison)
    md = candidate_markdown(cand, final, rubric, blind=False).replace(f"Candidate Name / ID:** {name} / WEB",
                                                                        f"Candidate Name:** {name}")
    return Outcome(name=name, files=[d.filename for d in docs], data=data, report_md=md, notices=notices)
