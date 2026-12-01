"""Document-type classification from filename cues and content cues."""
from __future__ import annotations

import re

from .models import Document

F_REFERENCE = re.compile(r"letter[\s_\-]*of[\s_\-]*rec|recommendation|reference", re.I)
F_TRANSCRIPT = re.compile(r"transcript|grade[\s_\-]*report|academic[\s_\-]*record", re.I)
F_CREDENTIAL = re.compile(r"certif|diploma|licen[sc]e|dd[\s_\-]?214|graduate[\s_\-]*certificate|spatialdatacert", re.I)
F_PORTFOLIO = re.compile(r"portfolio|sample[\s_\-]*work|work[\s_\-]*sample|writing[\s_\-]*sample", re.I)
F_COVER = re.compile(r"cover|\bcl\b|_cl_|_cl\b|letter[\s_\-]*of[\s_\-]*interest|motivation|statement[\s_\-]*of[\s_\-]*interest", re.I)
F_RESUME = re.compile(r"resume|r[eé]sum[eé]|\bcv\b|_cv|cv_|cv\d|curriculum|vita", re.I)
F_PACKET = re.compile(r"packet|application[\s_\-]*(?:materials|package)", re.I)

C_COVER = re.compile(
    r"dear\s+(?:hiring|sir|madam|mr|ms|mrs|dr|recruit|selection|search|committee|human|team|ocean|talent)|to whom it may concern"
    r"|i am (?:writing|excited|pleased|thrilled|delighted|eager|very interested|interested)[^.]{0,60}(?:apply|position|role|application|opportunity)"
    r"|please (?:accept|find) (?:this|my|the attached)[^.]{0,40}(?:application|resume|cv)|i would welcome the opportunity", re.I)
C_CLOSING = re.compile(r"\b(sincerely|respectfully|best regards|kind regards|warm regards|regards|yours truly|thank you for (?:your|the) (?:time|consideration))\b", re.I)
C_RESUME_SECTIONS = re.compile(r"^\s*(?:education|(?:professional |work |relevant |technical |related )?experience|employment|(?:technical |core )?skills|certifications?|publications|projects|(?:professional )?summary|objective|(?:professional )?profile|qualifications|work history)\b[^\n]{0,40}$", re.I | re.M)
C_ARTICLE = re.compile(r"\babstract\b[\s\S]{0,4000}?\b(?:introduction|keywords)\b|\bdoi\b\s*[:/]|\bjournal of\b|\bet al\.", re.I)
C_TRANSCRIPT = re.compile(r"official transcript|academic transcript|cumulative gpa|credit hours|semester hours|degree conferred|degree awarded|transcript evaluation|most recent program|term gpa|semester gpa", re.I)
C_DASH = r"(?:[-\u2013\u2014\ufffd]|to)"
C_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(?:19|20)\d{2}"
C_DATES = re.compile(r"(?:(?:19|20)\d{2}|" + C_MONTH + r")\s*" + C_DASH + r"\s*(?:(?:19|20)\d{2}|" + C_MONTH + r"|present|current|now)", re.I)
C_CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}|\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}", re.I)
C_DD214 = re.compile(r"certificate of release or discharge|dd form 214", re.I)


def classify(doc: Document) -> str:
    name = doc.filename
    text = doc.text or ""
    head = text[:3000]
    words = len(text.split())

    by_name = None
    if F_REFERENCE.search(name):
        by_name = "reference"
    elif F_TRANSCRIPT.search(name):
        by_name = "transcript"
    elif F_CREDENTIAL.search(name):
        by_name = "credential"
    elif F_PORTFOLIO.search(name):
        by_name = "portfolio"
    elif F_PACKET.search(name):
        by_name = "packet"
    elif F_COVER.search(name) and not F_RESUME.search(name):
        by_name = "cover_letter"
    elif F_RESUME.search(name):
        by_name = "resume"

    if not text.strip():
        return by_name or "other"

    cover_cues = len(C_COVER.findall(head)) + (1 if C_CLOSING.search(text[-1200:]) else 0)
    sections = len(C_RESUME_SECTIONS.findall(text)) + (len(re.findall(r"\b(?:EDUCATION|EXPERIENCE|SKILLS|PROJECTS|CERTIFICATIONS|COURSEWORK|OBJECTIVE)\b", text)) // 2)
    dates = len(C_DATES.findall(text))
    contact = bool(C_CONTACT.search(head[:800]))
    resume_like = sections >= 3 or (sections >= 1 and (contact or dates >= 2)) or (contact and dates >= 3)

    # strong content signals that override the filename
    if C_DD214.search(head):
        return "credential"
    if C_TRANSCRIPT.search(head) and not (sections >= 2 or dates >= 3):
        return "transcript"

    by_content = None
    if resume_like and cover_cues >= 2 and words > 700:
        by_content = "packet"
    elif cover_cues >= 2 and not resume_like:
        by_content = "cover_letter"
    elif resume_like:
        by_content = "resume"
    elif C_ARTICLE.search(head) and words > 1500 and sections < 3:
        by_content = "article"

    if by_name in ("reference", "credential", "transcript", "portfolio"):
        return by_name
    if by_name == "packet" or by_content == "packet":
        return "packet"
    if by_name and by_content and by_name != by_content:
        # filename vs content disagree: trust content when it is confident
        return by_content if (cover_cues >= 2 or resume_like) else by_name
    if by_name:
        return by_name
    if by_content:
        return by_content
    if words < 80:
        return "other"
    return "other"
