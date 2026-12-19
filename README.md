# Geospatial Applicant Screener

Screen hundreds of applications for **any geospatial role** — GIS analyst, remote sensing, geospatial data science, web GIS
development, cartography, survey/UAV/lidar, utilities, hydrology, emergency and health, defense/intel, marine, energy,
research, management — against the job's own requirements, with evidence for every score.

* **Define the job three ways:** pick one of **18 role presets**, paste a **job description / Statement of Work** and let the
  screener derive the criteria (it detects which of **25 geospatial skill areas** the posting emphasises, weights them, proposes
  must-have checks and keywords), or pick skill areas yourself.
* **Upload a resume → see the decision.** *Moves forward / Needs human review / Does not move forward*, the score, the
  reasoning, the arithmetic, every rule and point, and the quoted sentences behind them.
* **Rank hundreds at once.** Upload a folder's worth of files (any names, mixed resumes and cover letters, or a ZIP); files are
  grouped into applicants by content and ranked, with an Excel workbook and a review list.
* **Host it online** as a Streamlit app (password-protected, stateless) — see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
* Reads PDF, DOCX, DOC, TXT, RTF, HTML, ODT, XLSX, PPTX, ZIP, and scans/photos (OCR).
* Engines: **rules** (offline, free, deterministic), **llm** (Claude), **hybrid**. Private by default: contact details and names are
  redacted before any API call; `--blind` mode hides names.

> It ranks and explains; **a human makes every hiring decision.**
## Hosted Online
* [geospatial-applicant-screener](https://geospatial-applicant-screener.streamlit.app/)
## Quick start

```bash
pip install -r requirements-dev.txt

# the web app (preset / job description / custom criteria; one applicant or many)
streamlit run streamlit_app.py                 # http://localhost:8501

# command line
python -m geospatial_screener profiles                                        # list role presets
python -m geospatial_screener build-profile examples/job_descriptions/uav_survey_technician.txt
python -m geospatial_screener run --input examples/cross_domain --output output_demo --profile remote_sensing_analyst
python -m geospatial_screener run --input data/applications --output output --job-description posting.txt --organization "Acme GIS"
```

**→ Full walkthrough: [docs/TUTORIAL.md](docs/TUTORIAL.md)**

## Documents

| Document | Contents |
| --- | --- |
| [docs/TUTORIAL.md](docs/TUTORIAL.md) | Step-by-step: install, choose criteria, scan, run, read results, calibrate, Claude hybrid, blind mode |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Put the Streamlit app online (Community Cloud, Hugging Face, containers), passwords, privacy and compliance checklist |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Functional / non-functional requirements, assumptions, acceptance criteria |
| [docs/DESIGN.md](docs/DESIGN.md) | Architecture, skill library and profiles, scoring model, grouping, JD builder, LLM design, privacy |
| [docs/TASKS.md](docs/TASKS.md) | Task list and backlog |

## Layout

```
streamlit_app.py            hosted web app entry point  (streamlit_ui/: pages, result view, auth, state)
config/skill_library.yaml   25 skill areas (terms + points), must-have checks, defaults, interview questions
config/profiles/            18 role presets (areas + weights + checks); build your own or generate from a job description
geospatial_screener/        discover · extract · classify · grouping · scoring · jd_profile · llm · redact · report · pipeline · cli
webapp/                     optional local Flask interface with saved history
tests/                      pytest suite (runs offline, no API key needed)
examples/                   synthetic applicants (sample_applications, cross_domain) and job descriptions
Dockerfile, packages.txt, requirements.txt, .streamlit/   deployment files
data/  output*/             your applicant files and results — git-ignored, never commit
```

## Privacy and safety

* `data/`, `output*/`, secrets and common applicant file types are git-ignored. Keep real applications out of the repository.
* Users must register and sign in (employer or job-seeker accounts, scrypt-hashed passwords, lockout, recovery code, idle timeout). Resume files are never stored; users can export or delete their data. See `docs/SECURITY_PRIVACY.md` before going live.
* Claude modes need an API key **and** a consent tick; only redacted text is sent.
* Text inside applications is treated as data, never as instructions (prompt-injection resistant and flagged).

## Tests

```bash
python -m pytest -q
```

## License

Add a license of your choice before publishing (for example MIT).
