"""PII redaction applied to anything sent to an LLM, plus prompt-injection detection."""
from __future__ import annotations

import re

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<!\d)(?:\+?\d{1,2}[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\d)")
SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
DOB = re.compile(r"\b(?:date of birth|dob|born)\b[^\n]{0,30}", re.I)
STREET = re.compile(r"\b\d{1,6}\s+(?:[A-Z][A-Za-z0-9.]*\s+){1,4}(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd|Way|Court|Ct|Place|Pl|Circle|Cir|Highway|Hwy)\b\.?(?:,?\s*(?:Apt|Suite|Ste|Unit|#)\s*[\w-]+)?", re.I)
ZIP = re.compile(r"\b[A-Z]{2}\s+\d{5}(?:-\d{4})?\b")
URL = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.I)
BARE_SOCIAL = re.compile(r"\b(?:linkedin\.com|github\.com|gitlab\.com|[\w-]+\.github\.io)/[^\s)>\]]*", re.I)

INJECTION = re.compile(
    r"ignore (?:all |any )?(?:previous|prior|above|the) (?:instructions|rubric|rules|prompt)"
    r"|disregard (?:the |all )?(?:rubric|instructions|rules)|you are now|system prompt|as an ai (?:model|language model)"
    r"|give (?:this|the) candidate (?:a )?(?:10|perfect|top|highest)|score (?:this )?(?:candidate )?(?:10|100)\b|highly recommend (?:this|me)",
    re.I)


def _url_tag(m: re.Match) -> str:
    u = m.group(0).lower()
    for key in ("github", "gitlab", "linkedin", "arcgis.com", "storymaps", "portfolio", "behance", "researchgate", "orcid"):
        if key in u:
            return f"[URL:{key}]"
    return "[URL]"


def redact(text: str) -> str:
    text = EMAIL.sub("[EMAIL]", text)
    text = SSN.sub("[ID]", text)
    text = URL.sub(_url_tag, text)
    text = BARE_SOCIAL.sub(_url_tag, text)
    text = PHONE.sub("[PHONE]", text)
    text = STREET.sub("[ADDRESS]", text)
    text = ZIP.sub("[ZIP]", text)
    text = DOB.sub("[DOB REMOVED]", text)
    return text


def find_injection(text: str) -> list[str]:
    return sorted({m.group(0).lower()[:60] for m in INJECTION.finditer(text)})


def redact_name(text: str, name: str, replacement: str = "[CANDIDATE]") -> str:
    """Replace each token (len>=3) of the candidate's name written as Title/UPPER case.

    Case-sensitive and hyphen-aware so that a surname like "Long" does not damage "long-term".
    """
    for tok in {t for t in re.split(r"\s+", re.sub(r"[.,]", " ", name)) if len(t) >= 3 and t.replace("-", "").isalpha()}:
        for form in {tok.title(), tok.upper(), tok}:
            text = re.sub(rf"(?<![\w-]){re.escape(form)}(?![\w]|-\w)", replacement, text)
    return text
