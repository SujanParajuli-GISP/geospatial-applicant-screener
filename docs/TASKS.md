# Task List — Geospatial Applicant Screener

Legend: ✅ done in this repo · ⬜ open/optional. Estimates are for one developer.

## Phase 0 — Foundations
- [x] T-01 Project skeleton, `requirements.txt`, `.gitignore` (applicant data never committed) — *S*
- [x] T-02 Dataclasses (`models.py`) — *S*
- [x] T-03 Rubric YAML schema + loader + hash (`config.py`, `config/job_profile.yaml`) — *M*

## Phase 1 — Ingestion
- [x] T-10 File discovery, SHA-256 dedupe, skip project/output dirs (`discover.py`) — *S*
- [x] T-11 Safe zip extraction (path traversal, size cap) — *S*
- [x] T-12 Readers: PDF, DOCX (stdlib XML), TXT/MD/RTF/HTML/ODT, XLSX/CSV, PPTX — *M*
- [x] T-13 Legacy `.doc` via `antiword` if present, else text recovery — *S*
- [x] T-14 OCR hook (pytesseract/pdf2image optional) + `needs_ocr` quality flag — *M*
- [x] T-15 Text cache keyed by content hash — *S*

## Phase 2 — Candidate assembly
- [x] T-20 Document classifier (filename + content) — *M*
- [x] T-21 Identity extraction: e-mail, phone, name from content — *M*
- [x] T-22 Union-find grouping with confidence and reasons — *M*
- [x] T-23 Timestamp-proximity fallback, always flagged low confidence — *S*
- [ ] T-24 **Human step:** review the *Needs Review → Grouping* list on the real data; fix by moving files into per-candidate folders if needed — *M (depends on data)*

## Phase 3 — Evaluation
- [x] T-30 Rules engine: keyword evidence, applied vs list, corroboration, saturation — *L*
- [x] T-31 Snippet extraction with file attribution — *M*
- [x] T-32 Years-of-experience, leadership, certification signals — *S*
- [x] T-33 Missing-cover-letter re-normalization (A-3) — *S*
- [x] T-34 Gates + thresholds + recommendation — *S*
- [x] T-35 Interview-question bank selection — *S*
- [x] T-36 LLM engine: prompt from rubric, JSON output, cache, retries (`llm.py`) — *L*
- [x] T-37 Redaction + prompt-injection guard — *M*
- [x] T-38 Hybrid orchestration + disagreement flag — *M*

## Phase 4 — Output
- [x] T-40 SOW-format Markdown report — *M*
- [x] T-41 XLSX (Ranked / Needs Review / Files) and CSV — *M*
- [x] T-42 `summary.md` and `run_log.json` — *S*
- [x] T-43 `--blind` mode + `id_map.csv` — *S*

## Phase 5 — Operation & quality
- [x] T-50 CLI (`scan`, `run`, `explain`) with progress — *M*
- [x] T-51 Unit tests (scoring, grouping, redaction, normalization, reports) — *M*
- [x] T-52 Synthetic sample applications for a runnable demo — *S*
- [x] T-53 Docs: README, TUTORIAL — *M*
- [ ] T-54 **Calibration:** score 10–15 candidates you already know; adjust `thresholds`/`target_points` until the ranking matches expert judgment — *M (you)*
- [ ] T-55 **Pilot:** `--engine hybrid --limit 20`, compare engines, inspect disagreements — *M (you)*
- [ ] T-56 Full run on all applications; review *Needs Review*; shortlist — *M (you)*

## Phase 6 — Web interface
- [x] T-60 Per-term scoring breakdown recorded by the rules engine (`TermDetail`) — *S*
- [x] T-61 Serializer that captures every metric behind a decision (`serialize.py`) — *M*
- [x] T-62 Decision mapping (advance / review / decline) in the rubric — *S*
- [x] T-63 Flask app: upload, evaluate, history, rubric, downloads, delete, CSRF, size/type limits (`webapp/`) — *M*
- [x] T-64 Result page: decision banner, threshold scale, reasoning, score math, gates, per-term tables, signals, flags — *M*
- [x] T-65 Optional Claude second opinion with explicit consent and Rules-vs-Claude comparison — *S*
- [x] T-66 Web tests (render, decisions, CSRF, bad uploads, deletion, no temp files left) — *S*
- [x] T-67 Authentication for hosting: superseded by account sign-in (T-88) (Phase 8); the Flask app stays local-only — *M*

## Phase 7 — Any geospatial role (v2)
- [x] T-70 Rename to *Geospatial Applicant Screener* (folder, package `geospatial_screener`, UI, docs) — *S*
- [x] T-71 Skill library: 25 areas with terms, targets, interview questions; reusable must-have checks (`config/skill_library.yaml`) — *L*
- [x] T-72 Role profiles + composer (areas → weights → compiled rubric), legacy single-file rubrics still load — *M*
- [x] T-73 18 role presets (GIS, remote sensing, data science/engineering, web GIS, cartography, survey/UAV/lidar, manager, domains, research) — *M*
- [x] T-74 Job-description builder: section-aware area detection, weights, gates, years, title, suggested keywords (`jd_profile.py`) — *L*
- [x] T-75 Custom job-specific keywords as a scored area; employer/title ignore phrases — *S*
- [x] T-76 Generalise narrative, interview questions, LLM prompt and cover-letter rule to arbitrary areas — *M*
- [x] T-77 CLI: `profiles`, `build-profile`, `--profile`, `--job-description`, `--max-llm`; pipeline accepts in-memory rubric — *S*
- [x] T-78 Cross-domain sample applicants and job descriptions; tests that each specialist scores best under their own role — *M*
- [ ] T-79 **Calibrate the new presets on your own applicants** (targets and thresholds are estimates outside the GIS-analyst profile) — *M (you)*

## Phase 8 — Hosted Streamlit app
- [x] T-80 Streamlit app: job criteria, single-applicant evaluation with full metrics view, batch ranking with downloads — *L*
- [x] T-81 Password gate, secrets handling, safe rendering of applicant text, consent for Claude, batch Claude cap — *M*
- [x] T-82 Deployment files: requirements, `packages.txt`, Dockerfile, `.streamlit` config and secrets example — *S*
- [x] T-83 `docs/DEPLOYMENT.md` (Streamlit Community Cloud, Hugging Face, containers, access control, compliance checklist) — *M*
- [x] T-84 Headless Streamlit tests (pages, dashboard, board, detail view, JD flow, exports, blind bulk import, password gate) — *M*
- [x] T-87 Dashboard redesign (Huntr-style): top nav, KPI dashboard, kanban pipeline, applicant detail with score ring and radar, export menu — *L*
- [x] T-88 Accounts, roles, consent, export/delete, lockout, recovery code (`accounts.py`, `accounts_ui.py`); job-seeker pages, learning catalog and plan; CRM-style restyle; `docs/SECURITY_PRIVACY.md`, `docs/PRODUCT_ROADMAP.md`
- [ ] T-85 **You:** push to GitHub, deploy, set `EMPLOYER_INVITE_CODE`, use persistent storage for `SCREENER_DB`, restrict viewers, test with sample data before real applicants — *S (you)*
- [ ] T-86 **You:** confirm with HR/legal the data-handling and AI-in-hiring requirements that apply (DEPLOYMENT.md §9) — *S (you)*

## Backlog (not in v1)
- [ ] B-08 Claude-assisted criteria generation from a job description (paraphrase-aware, with the offline builder as fallback)
- [ ] B-09 Persistent, access-controlled history for the hosted app (database + per-user login) if teams need shared review
- [ ] B-10 Non-English vocabulary packs for the skill library
- [ ] B-11 Library growth loop: report terms applicants use that the library missed, to extend it
- [x] B-01 Bulk-run web UI: delivered in the Streamlit app, page 3 (Phase 8)
- [ ] B-02 Batch API mode for LLM scoring (50% cheaper, asynchronous)
- [ ] B-03 Local/offline LLM engine (Ollama) for fully private runs
- [ ] B-04 Cluster/Dedup same applicant across multiple postings
- [ ] B-05 Evidence-link checks (GitHub/portfolio URLs) with explicit user consent
- [ ] B-06 Rubric A/B comparison report (how rankings change when weights change)
- [ ] B-07 Adverse-impact monitoring dashboard (when demographic data is available to HR, not to the tool)

## Definition of done (v1)
All acceptance criteria in `REQUIREMENTS.md §8` pass; `pytest` is green; the tutorial can be followed end to
end on `examples/sample_applications` without edits.
