# Requirements — Geospatial Applicant Screener

Status: v2.0 (geospatial, multi-role, hosted) · Audience: hiring panel (SME / team lead), contributors

## 1. Purpose

A hiring SME needs to shortlist **300+ applications** for a geospatial role. The tool started with a *Senior GIS Analyst /
GIS Support Specialist* SOW (still shipped as the `gis_analyst` profile and the acceptance reference) and now covers **every
domain of the geospatial field**: GIS analysis and administration, remote sensing, geospatial data science and engineering,
web GIS and software development, cartography, surveying/UAV/photogrammetry/lidar, and application domains such as
environmental, planning and transportation, utilities, water and flood risk, emergency and health, defense/intelligence,
marine, geology and energy, plus leadership and research roles. Reading every resume and cover letter line by line is not
feasible. This tool ingests the raw application files, scores each candidate against **the job's own Statement of Work /
job description and requirements**, and produces a ranked, evidence-backed shortlist **that a human reviews and decides on**.

The tool is available as a command-line pipeline, a local Flask interface, and a **hosted Streamlit web app** (upload a
resume → decision with every metric; or rank many applicants).

> The tool **assists** screening. It never rejects anyone on its own authority: every score is
> accompanied by quoted evidence so a human can verify, override, and own the decision.

## 2. Users and context

| Role | Need |
|---|---|
| Hiring SME / team lead (primary) | Ranked list, evidence per score, interview questions, a way to audit borderline cases |
| HR / recruiter | Confirm process is consistent, reproducible, and bias-reduced |
| Contributor / maintainer | Change the rubric or job without editing code |

## 3. Real-world input conditions (observed in the actual applicant folder)

The requirements are driven by what the applicant folder really looks like:

* ~318 files in one flat folder: `.pdf` (≈250), `.docx` (≈63), `.doc` (3), `.jpg` (1), `.zip` (1).
* **No consistent naming.** Examples: `Resume.pdf`, `Cover Letter.pdf`, `Resume (2).pdf`,
  `Adam_Gartelman_Resume.pdf`, `AlAttabi_CV2.1 (4).docx`, `Resume 8_31_2026.pdf`.
* Cover letters and resumes for one applicant are **separate files**, sometimes with generic names.
* Some applicants uploaded duplicates (`... (1).pdf`, `.docx.pdf`), transcripts, a DD-214, a letter of
  recommendation, a certificate scan, a journal article, a portfolio.
* Some applicants submitted a resume only; some a combined "application packet" PDF.
* Scanned / image-only PDFs and photos exist; legacy `.doc` exists; filenames contain mojibake.

## 4. Functional requirements

Priority: **M** = must, **S** = should, **C** = could.

### 4.1 Ingestion

| ID | Requirement | Pri |
|---|---|---|
| F-01 | Read `.pdf`, `.docx`, `.doc`, `.txt`, `.md`, `.rtf`, `.html`, `.odt`, `.xlsx`, `.csv`, `.pptx`. | M |
| F-02 | Read images (`.jpg/.png/.tif`) and scanned PDFs through optional OCR; if OCR is unavailable, flag the file for manual review instead of silently scoring it as empty. | M |
| F-03 | Safely extract `.zip` uploads (guard against path traversal and zip bombs) and treat contents as additional files. | S |
| F-04 | Detect and ignore exact duplicate files (SHA-256) and report them. | M |
| F-05 | Never modify or move the original applicant files (read-only). | M |
| F-06 | A single unreadable/corrupt file must not stop the run; record the error and continue. | M |

### 4.2 Candidate assembly

| ID | Requirement | Pri |
|---|---|---|
| F-10 | Support two layouts: **folder per candidate** and **flat folder** of mixed files. | M |
| F-11 | Classify each document as resume/CV, cover letter, portfolio/work sample, transcript/certificate, reference/recommendation, or other. Use filename **and** content cues. | M |
| F-12 | In a flat folder, group files into candidates using (in order of confidence): shared e-mail / phone → same extracted name → similar normalised filename. Upload-timestamp proximity is available but **off by default** because it merged strangers on the real data. | M |
| F-13 | Every grouping made on weak evidence (timestamp only, or generic filenames) must be flagged `grouping_confidence = low` and listed for human verification. | M |
| F-14 | Extract a candidate display name from content when the filename has none. | M |
| F-15 | Documents that are not applications (journal article, DD-214) must not inflate a score; they are kept as supplementary evidence with reduced weight and a note. | S |

### 4.3 Evaluation (maps 1:1 to the SOW prompt)

| ID | Requirement | Pri |
|---|---|---|
| F-20 | Score five dimensions with the SOW weights: Enterprise GIS & DB (30), Spatial Analysis/Modeling/Coding (30), Data Integration & QA/QC (20), Environmental Domain & Cartography (10), Stakeholder Collaboration (10). Raw score 1–10, weighted to /100. | M |
| F-21 | Every raw score must be backed by **verbatim evidence snippets** with file name. No evidence → lowest score, never an assumption. | M |
| F-22 | Rubric (dimensions, weights, keywords, thresholds, gates) lives in a YAML file, not in code. | M |
| F-23 | Missing cover letter → add the note *"Cover letter not provided; score adjusted on a 90-point scale re-normalized to 100%."* and re-normalize (see Assumption A-3). | M |
| F-24 | Distinguish **applied** experience (in a project/role sentence) from a **skills-list mention**; weight applied evidence higher. | S |
| F-25 | Recommendation categories: Highly Recommend / Recommend / Keep on Hold / Reject, from configurable thresholds. | M |
| F-26 | **Must-have gates** (e.g. Esri/ArcGIS evidence, Python or SQL evidence). A failed gate caps the recommendation at *Keep on Hold* and states why. | S |
| F-27 | Report leadership indicators (led/managed/mentored) and stated years of experience as informational fields and tie-breakers, since the role is a team-lead role. They do **not** change the 100-point score. | S |
| F-28 | Three engines: `rules` (offline, free, deterministic), `llm` (Claude), `hybrid` (rules for all, LLM for candidates at or above a rule-score cutoff). | M |
| F-29 | LLM arithmetic is never trusted: totals and recommendations are computed in code from the LLM's raw scores. | M |
| F-30 | When rules and LLM scores differ by more than a configurable amount, flag the candidate for human review. | S |

### 4.4 Output

| ID | Requirement | Pri |
|---|---|---|
| F-40 | One Markdown report per candidate in **exactly** the SOW output format (Candidate Overview, Score Breakdown table, Key Strengths, Gaps & Risks, Interview Focus, Final Justification). | M |
| F-41 | A ranked summary as `shortlist.xlsx` (sheets: Ranked, Needs Review, Files) and `shortlist.csv`. | M |
| F-42 | A `summary.md` with counts per recommendation, the top-N table, and run statistics. | M |
| F-43 | A "needs review" list: unreadable files, OCR-needed files, low-confidence groupings, gate failures, rules/LLM disagreement, candidates with no resume. | M |
| F-44 | Re-running is **resumable and cheap**: text extraction and LLM responses are cached by content hash; changing the rubric re-scores without re-reading files. | M |

### 4.4b Web interface

| ID | Requirement | Pri |
|---|---|---|
| F-60 | A web page lets a user upload one applicant's resume (required), cover letter and other documents (optional). | M |
| F-61 | The result states plainly whether the application **moves forward**, needs **human review**, or **does not move forward**. | M |
| F-62 | The result shows every metric used: final score, thresholds and the position on them, the written reasoning, each dimension's weight / raw / weighted / evidence points vs target, the arithmetic of the total, must-have checks, per-term points with the factors applied, terms not found, quoted evidence, signals, flags and the files read. | M |
| F-63 | Results are stored, listed (filter/search/sort), downloadable (SOW report `.md`, metrics `.json`) and deletable. | S |
| F-64 | Uploaded files are processed in memory/temp space and deleted at once; only results are stored. | M |
| F-65 | Optional Claude second opinion, only with an API key and explicit per-upload privacy confirmation; rules vs Claude shown side by side. | S |
| F-66 | Basic web hardening: CSRF token, file-type allow-list, size limit, no caching of applicant pages, localhost-only by default. | M |

### 4.4c Multi-role criteria (any geospatial domain)

| ID | Requirement | Pri |
|---|---|---|
| F-70 | A **skill library** defines reusable geospatial skill areas (terms with point values, targets, interview questions) covering at least: enterprise GIS/databases, spatial coding, data integration/QA-QC, remote sensing, geospatial data science/ML, web GIS/software development, data engineering/cloud, UAV/photogrammetry, lidar/3D, surveying/geodesy, cartography, spatial analysis/modeling, and the application domains listed in §1, project leadership, research, stakeholder collaboration. | M |
| F-71 | A **role profile** selects areas and weights from the library (weights rescaled to 100), must-have checks, expected years and optional overrides (thresholds, ignore phrases). At least ten role presets ship, including the original GIS-analyst SOW with unchanged weights and results. | M |
| F-72 | **Criteria from a job description / SOW:** given pasted or uploaded text, the tool detects which skill areas the posting emphasises (required lines weigh more than preferred, benefits/boilerplate ignored), proposes weights, must-have checks, minimum years and job title, and suggests job-specific keywords not in the library. A person can review and edit all of it before use. | M |
| F-73 | Custom job-specific keywords become a scored area; the employer name and job title never earn points. | S |
| F-74 | A user can compose criteria manually by choosing library areas and weights. | S |
| F-75 | Reports, the LLM prompt, interview questions and the decision logic follow the **active criteria**, not a fixed set of dimensions. | M |
| F-76 | Criteria can be exported as YAML and reloaded (`--config`), so the basis of a shortlist can be kept on record. | S |
| F-77 | A strong applicant for a role scores highest under that role's profile (validated on cross-domain sample applicants) and reaches *Recommend* under it. | M |

### 4.4d Hosted web app

| ID | Requirement | Pri |
|---|---|---|
| F-80 | A Streamlit app offers: job criteria (preset / job description / custom), single-applicant evaluation with the full metrics view, and batch ranking of many files or one ZIP with downloads (Excel, CSV, report ZIP, summary). | M |
| F-81 | The app is **stateless**: no server-side database; files processed in memory/temp space and discarded; results held only in the browser session. | M |
| F-82 | Access control: registration and sign-in with role-based pages (employer / job seeker); scrypt-hashed passwords, lockout, recovery code, idle timeout, consent record, data export and account deletion; optional employer invite code. Resume files are never stored. See `docs/SECURITY_PRIVACY.md`. | M |
| F-85 | Job-seeker mode: resume check against a role or pasted posting; match score, per-area gaps, resume-writing fixes; learning plan with curated resources, career paths and YouTube searches; optional saved scores and progress tracker. | M |
| F-83 | Deployable to Streamlit Community Cloud, Hugging Face Spaces, or any container host from this repository (requirements, system packages, Dockerfile, secrets example). | M |
| F-84 | The Claude option appears only when a key is configured and requires a per-run privacy confirmation; batch Claude use is capped by a user-set maximum. | M |

### 4.5 Operation

| ID | Requirement | Pri |
|---|---|---|
| F-50 | CLI: `scan` (dry run: what was found / grouped / unreadable), `run` (full pipeline), `explain` (one candidate). | M |
| F-51 | Options: `--engine`, `--blind`, `--limit`, `--only`, `--workers`, `--top`, `--config`, `--input`, `--output`. | M |
| F-52 | Progress output and a `run_log.json` with versions, config hash, counts, and timings. | S |

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| N-01 | **Privacy.** Applicant data stays on the user's machine in `rules` mode. In `llm`/`hybrid` mode only redacted text (no e-mail, phone, street address, DOB, SSN-like numbers) is sent to the API; this is disclosed in the docs. The tool refuses to run in LLM mode without `--allow-llm` or config opt-in. |
| N-02 | **Repo safety.** Applicant files, caches, and outputs are git-ignored by default; the app lives in its own folder so `git add .` cannot publish resumes. |
| N-03 | **Bias reduction.** Name, contact details, photos, and demographic cues are excluded from scoring. `--blind` also replaces names with IDs in all outputs until the human opts to reveal them via `id_map.csv`. Education prestige, school names, and employment gaps are not scored. |
| N-04 | **Explainability.** Any score can be traced to snippets and the rubric version. |
| N-05 | **Reproducibility.** `rules` mode gives identical output for identical input + config. |
| N-06 | **Performance.** 300 candidates in `rules` mode in a few minutes on a laptop; LLM mode parallelised with retries and back-off. |
| N-07 | **Portability.** Python ≥ 3.10, Windows/macOS/Linux, minimal pure-Python dependencies (`pypdf`, `pyyaml`, `openpyxl`); `anthropic` and OCR are optional. |
| N-08 | **Maintainability.** Typed dataclasses, small modules, unit tests for scoring, grouping, redaction, and reporting. |
| N-09 | **Cost control.** Hybrid mode, caching, and a `--limit` flag; per-run token usage is logged. |

## 6. Out of scope (v1)

* Making the hiring decision, sending rejection mail, or integrating with an ATS.
* Verifying claims (employment, certifications, GISP status), or reading outside links (GitHub, portfolio sites).
* Scoring education level/institution, citizenship, security clearance, or location (note: SOW eligibility
  items such as clearance or remote constraints are for HR to check separately).
* A multi-user accounts system, saved cross-session history in the hosted app, or an ATS integration.

## 7. Assumptions (please confirm)

* **A-1 Rubric source.** The SOW, weights, and output format are taken verbatim from the supplied prompt.
* **A-2 Position name.** The title printed in reports comes from the active profile (job description title, preset title, or custom).
* **A-7 Targets for new roles are starting estimates.** The GIS-analyst profile was calibrated on a real pool of ~200 applications;
  the other presets and job-description-derived criteria use the same scale and reasoned targets, validated on synthetic
  applicants only. Calibrate on applicants you know before relying on the thresholds (Tutorial §6).
* **A-8 Keyword vocabulary is English-language and tool-centric.** People who describe equivalent work in other words may be
  under-scored; hence the review list and the Claude hybrid option. Add terms to the library when you see misses.
* **A-9 Hosting is the owner's responsibility.** A public URL is reachable by anyone; the password and platform sharing settings
  must be configured, and the owner must confirm data-handling and AI-in-hiring rules that apply to them.
* **A-3 "90-point scale".** The prompt does not say which 10 points vanish without a cover letter. This tool
  assumes the cover-letter-dependent dimension is **Stakeholder Collaboration (10%)**: when there is no cover
  letter, that dimension is shown for information but excluded from the total, and the remaining 90 points
  are re-normalized to 100. This is configurable (`missing_cover_letter` in the rubric file).
  If you would rather evaluate the stakeholder dimension from the resume alone, set `mode: none`.
* **A-4 Thresholds.** Default: ≥ 85 Highly Recommend, ≥ 70 Recommend, ≥ 50 Keep on Hold, otherwise Reject.
  Rule-based scores are conservative (keyword evidence), so **calibrate** on ~15 candidates you already know (Tutorial §9).
* **A-5 Rules are a screen, not a judge.** Keyword evidence finds capable people who describe their work
  in standard terms and may under-score people who describe it differently; hence the `hybrid` engine and the
  "Needs Review" list.
* **A-6 Reject means "not shortlisted for interview",** not a final employment decision.

## 8. Acceptance criteria

1. `scan` on the real folder lists every file, flags unreadable/OCR-needed ones, and shows grouped candidates with confidence.
2. `run --engine rules` completes without manual intervention and produces the reports, workbook, CSV, and summary.
3. For a planted test set (`examples/sample_applications`) the expected candidate ranking is reproduced under the GIS-analyst profile, and for `examples/cross_domain` each applicant scores highest under their own role profile (test suite).
4. Each report matches the SOW output format and every strength cites a file + snippet.
5. A candidate without a cover letter shows the exact normalization note and a re-normalized total.
6. `--blind` output contains no candidate names; `id_map.csv` is the only place names and IDs meet.
7. In LLM mode, no e-mail/phone appears in the request payload (unit-tested on the redaction function).
8. Re-running changes nothing and calls no API unless the file contents, model, or prompt version changed.
9. A pasted job description produces proposed criteria (areas, weights, must-have checks, years) whose top area matches the job's core domain for each sample posting (test suite).
10. The Streamlit app loads all pages without errors, shows the decision and every metric for an evaluated applicant, and blocks all content until the password is entered when `APP_PASSWORD` is set (test suite).
