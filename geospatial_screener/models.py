"""Plain dataclasses shared by every pipeline stage."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# Document types that count as "core" application material.
CORE_TYPES = {"resume", "cover_letter", "packet", "portfolio"}
RESUME_TYPES = {"resume", "packet"}
COVER_TYPES = {"cover_letter", "packet"}

RECOMMENDATIONS = ["Highly Recommend", "Recommend", "Keep on Hold", "Reject"]


@dataclass
class Document:
    path: Path
    rel: str                       # path relative to the input root (for display)
    sha: str
    size: int
    mtime: float
    origin: str = "file"           # file | zip
    group_hint: Optional[str] = None   # folder name when applicants are in sub-folders
    duplicate_of: Optional[str] = None
    # filled by extract
    text: str = ""
    method: str = ""
    quality: str = "ok"            # ok | low | needs_ocr | empty | error | unsupported
    warnings: list[str] = field(default_factory=list)
    error: Optional[str] = None
    # filled by classify / grouping
    doc_type: str = "other"
    name_guess: Optional[str] = None
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    candidate_id: Optional[str] = None

    @property
    def filename(self) -> str:
        return self.path.name

    @property
    def usable(self) -> bool:
        return self.quality in ("ok", "low") and len(self.text.strip()) > 0


@dataclass
class Candidate:
    id: str
    name: str
    docs: list[Document]
    grouping_confidence: str = "high"          # high | medium | low
    grouping_reasons: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)

    @property
    def has_resume(self) -> bool:
        return any(d.doc_type in RESUME_TYPES and d.usable for d in self.docs)

    @property
    def has_cover(self) -> bool:
        return any(d.doc_type in COVER_TYPES and d.usable for d in self.docs)

    @property
    def usable_docs(self) -> list[Document]:
        return [d for d in self.docs if d.usable]


@dataclass
class Evidence:
    file: str
    snippet: str
    term: str = ""


@dataclass
class TermDetail:
    """How one rubric term contributed to a dimension (rules engine)."""
    term: str
    base: float                     # points defined in the rubric
    points: float                   # points actually earned after the factors below
    applied: bool                   # found in a real sentence about work (not just a skills list)
    mentions: int = 0
    applied_factor: float = 1.0
    other_doc_factor: float = 1.0
    corroboration: float = 1.0
    cover_only: float = 1.0
    depth: float = 1.0
    file: str = ""
    doc_type: str = ""
    snippet: str = ""


@dataclass
class DimScore:
    key: str
    label: str
    weight: float
    raw: float                      # 1..10
    evidence: list[Evidence] = field(default_factory=list)
    matched_terms: list[str] = field(default_factory=list)
    missing_terms: list[str] = field(default_factory=list)
    excluded: bool = False          # excluded from the total (missing cover letter)
    points: float = 0.0             # raw evidence points (rules engine) before saturation
    target: float = 0.0             # points needed for 10/10
    term_details: list[TermDetail] = field(default_factory=list)
    unmatched: list[tuple[str, float]] = field(default_factory=list)   # (term, base points) not found

    @property
    def weighted(self) -> float:
        return round(self.raw / 10.0 * self.weight, 1)


@dataclass
class Evaluation:
    engine: str                     # rules | llm
    dims: list[DimScore]
    total: float = 0.0
    recommendation: str = "Reject"
    normalization_note: str = ""
    gate_failures: list[str] = field(default_factory=list)
    strengths: list[tuple[str, str]] = field(default_factory=list)   # (area, text)
    gaps: list[tuple[str, str]] = field(default_factory=list)
    questions: list[tuple[str, str]] = field(default_factory=list)   # (probe, question)
    justification: str = ""
    years_stated: Optional[int] = None
    career_span: Optional[int] = None
    leadership_hits: int = 0
    leadership_snippet: str = ""
    certifications: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    rule_total: Optional[float] = None      # rules score kept when the LLM is final
    usage: dict = field(default_factory=dict)

    def dim(self, key: str) -> DimScore:
        return next(d for d in self.dims if d.key == key)
