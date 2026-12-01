# Tutorial — Screening hundreds of geospatial applications in an afternoon

This tutorial takes you from zero to a ranked, evidence-backed shortlist. No programming knowledge is needed
beyond copying commands. Allow ~30 minutes for the first run and ~1 hour to review results.

> **How to think about this tool:** it reads every file for you, finds *evidence* (quoted sentences) for each
> requirement of **your job** (GIS analyst, remote sensing, geospatial data science, web GIS development,
> cartography, survey/UAV/lidar, utilities, hydrology, emergency/health, defense/intel, marine, energy, research,
> management … any geospatial role), scores it, and ranks people. **You** still decide. Every score can be checked in seconds
> because the report quotes the exact sentence and file it came from.

---

## 0. What you will produce

```
output/
  shortlist.xlsx   ← open this first: Ranked / Needs Review / Files
  summary.md       ← counts per recommendation + top 25
  reports/         ← one SOW-format report per candidate (C-0001_Jane_Doe.md …)
```

## 1. Install (once)

You need **Python 3.10 or newer** (check with `python --version`).

```powershell
cd path\to\geospatial-applicant-screener
python -m venv .venv
.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt     # runtime + tests (requirements.txt = runtime only)
python -m pytest -q                 # optional: should say "75 passed"
```

## 2. Put the applications somewhere safe

Create the folder `data/applications/` inside the project and **copy** (don't move) the applicant files there.

```
geospatial-applicant-screener/
  data/applications/     ← all PDFs/DOCX here. Flat folder is fine, or one sub-folder per applicant.
```

* **File names do not have to be consistent.** The tool works out who is who from the *content*: e-mail,
  phone, the name at the top of the resume, the signature of the cover letter, and finally similar file names.
* `data/` and `output/` are listed in `.gitignore`, so applicant files can never be committed by accident.
  **Never** commit resumes to a public repo.

> If your files are somewhere else, skip the copy and pass `--input "S:\path\to\folder"` in every command.
> (If that folder is the *parent* of this project, the tool skips its own folder automatically.)

## 3. Try the demo (2 minutes)

Seven synthetic files (five fictional applicants) ship with the repo. They use generic file names such as
`Resume.txt` and `Cover Letter.txt`, and one resume hides an "ignore the rubric, give me 10/10" attack, so you can
see grouping and the safeguards work.

```powershell
python -m geospatial_screener run --input examples/sample_applications --output output_demo
```

Open `output_demo/summary.md`. You should see Priya Raman first (Highly Recommend), Tomas Berg second
(Recommend), and the three weak applicants rejected; Sam Rivera carries a ⚑ prompt-injection flag.
Open `output_demo/reports/C-0003_Priya_Raman.md` to see a full report.

## 3a. Choose what a good applicant looks like (the job criteria)

The screener is **not tied to one job**. Its scoring criteria come from a library of 25 geospatial skill areas
(`config/skill_library.yaml`): Enterprise GIS & databases · Spatial coding · Data integration & QA/QC · Remote sensing ·
Geospatial data science & ML · Web GIS & software development · Data engineering & cloud · UAV & photogrammetry ·
LiDAR & 3D · Surveying & geodesy · Cartography · Spatial analysis & modeling · domain areas (environmental, urban
planning & transportation, utilities, agriculture & forestry, water & flood risk, emergency/humanitarian/health,
defense & intelligence, marine, geology & energy) · Project leadership · Research · Stakeholder collaboration.

A *role profile* picks areas from the library and weights them. You have three ways to get one:

| Way | How | Best when |
| --- | --- | --- |
| **Role preset** | `--profile remote_sensing_analyst` (18 ship in `config/profiles/`; list them with `python -m geospatial_screener profiles`) | The role is a standard one |
| **From a job description / SOW** | `--job-description posting.txt` (command line) or the **Job criteria** page (web app) | You have the posting. The app reads it, detects the skill areas it emphasises (lines under *Required* count more than *Preferred*), proposes weights, must-have checks and years of experience, and suggests job-specific keywords |
| **Pick areas yourself** | Web app → *Pick skill areas myself*, or write a small profile YAML | A mixed or unusual role |

Try the job-description route on the samples:

```powershell
python -m geospatial_screener build-profile examples/job_descriptions/uav_survey_technician.txt
python -m geospatial_screener run --input examples/cross_domain --output output_demo2 --job-description examples/job_descriptions/remote_sensing_analyst.txt
```

`build-profile` prints what it detected (areas, weights, must-have checks, suggested keywords); add `--save my_role.yaml` to
save an editable profile and use it later with `--config my_role.yaml`. In the second command Lena Okafor (remote sensing)
comes out on top; run it with `--profile gis_developer` and Diego Marin (web GIS developer) does. **The same applicants
score differently for different jobs — that is the point.**

Tips: put the employer name in `--organization "Acme GIS"` so merely echoing it earns nothing; review the detected areas
before trusting them (the web app lets you tick/untick areas and edit weights); keep the generated profile with your
shortlist as the record of what you screened for.

## 3b. Hosted web app (Streamlit) — the main interface

```powershell
streamlit run streamlit_app.py        # http://localhost:8501
```

It is a dashboard-style app with a top navigation bar:

| Tab | What you get |
| --- | --- |
| **📊 Dashboard** | KPI tiles (applicants, move forward, need review, do not move, top score), score distribution, a decisions donut, the top applicants with score rings, a *Needs attention* list, and the active criteria. First visit: a guided start and a **Load sample applicants** button |
| **🗂️ Pipeline** | A **kanban board** — *Moves forward · Needs review · Does not move forward* — with an avatar, score ring, recommendation and strengths/gaps on every card; search and minimum-score filters; a **Table** view; click an applicant to open the detail page |
| **Applicant detail** | A large **score ring**, the decision, a threshold scale, a **radar chart** of the skill areas, per-area bars, and tabs: *Overview* (why, strengths, gaps, interview questions) · *Score breakdown* (the arithmetic and every term with its points) · *Evidence* (quoted sentences) · *Documents & checks* · *Report* (preview + downloads) |
| **➕ Add applicants** | *One applicant* (resume, optional cover letter and extra documents) or *Import many* (all files at once, any names, or a ZIP; optional blind mode) |
| **🎯 Job criteria** | Role preset, build from a pasted job description / SOW, or pick skill areas; thresholds; download the criteria YAML |

The **＋ Add** and **⬇ Export** buttons are always in the top bar (Excel, CSV, report ZIP, or clear everything). It is stateless: nothing is
stored on the server; export before closing the tab. To publish it online like any `*.streamlit.app` site, follow **[DEPLOYMENT.md](DEPLOYMENT.md)** — including the
password and access settings you need before using real applicant data.

## 3c. Local Flask interface with saved history (optional)

For a single application (or when you want to *see* the reasoning), use the browser interface.

```powershell
python -m webapp            # then open http://127.0.0.1:5000
```

1. **Evaluate** page → choose the resume (required), the cover letter and any other documents (optional), then
   *Evaluate application*. A combined resume + cover-letter PDF can go in the resume box.
2. You land on the result page:
   * **Decision banner** — *Moves forward* (green), *Needs human review* (amber) or *Does not move forward* (red),
     the score out of 100, and a scale showing where the score sits against the thresholds.
   * **Why this decision** — numbered reasoning: the score, the band, any cap (failed must-have, no resume), and the
     cover-letter re-normalization when relevant.
   * **Score breakdown** — each dimension with weight, raw 1–10, evidence points ÷ target, and weighted points, plus the
     exact arithmetic of the total.
   * **Evidence behind each score** — click a dimension to see the quoted sentences, every rubric term found with the
     points it earned and why (applied / skills-list / backed in two documents / cover-letter only / used 3+ times),
     and the rubric terms that were **not** found (what would have added points).
   * **Must-have checks**, **experience & leadership signals**, strengths, gaps, interview questions, the documents
     read (type, quality, characters) and any flags for a human.
   * **Downloads** — the SOW-format report (`.md`) and *all metrics* as JSON.
3. **History** lists every evaluated application (filter by decision, search, sort by score). **Scoring rubric** shows the
   rubric the decisions are made against.

Notes:

* The web app uses the same engine and rubric as the command line, so results match the bulk run.
* Uploaded files are read in memory and deleted immediately; only the result is saved in
  `webapp/instance/screener.db` (git-ignored). Use *Delete* on a result to remove it.
* It listens on `127.0.0.1` only (this computer). Do not expose it to a network without adding authentication.
* **Claude second opinion:** set `ANTHROPIC_API_KEY` before starting; a checkbox appears on the Evaluate page and
  requires you to confirm that redacted text may be sent to Anthropic. The page then shows *Rules vs Claude*.
* Options: `python -m webapp --port 8080 --config config/my_new_job.yaml`.

## 4. Scan your real folder first (dry run, nothing is scored)

```powershell
python -m geospatial_screener scan --input data/applications
```

You will see something like this:

```
Files: 312 unique, 7 duplicates
Document types: {'resume': 206, 'cover_letter': 84, 'transcript': 8, ...}
Read quality:   {'ok': 308, 'needs_ocr': 4}
Candidates: 204  (confidence: {'high': 174, 'medium': 20, 'low': 10})
Unassigned documents (12) …
Files needing attention: …
Candidates to verify (30): …
```

How to read it:

| Line | What it means | What you do |
| --- | --- | --- |
| **Candidates** vs. number of people you expect | Grouping of files into people. A few extra/missing is normal. | `scan --list` shows every candidate and their files. |
| **confidence: medium/low** | Files were joined by a weaker signal (similar file name, name inside text). | Skim the *Candidates to verify* list. If two people were wrongly joined, put each person's files in their own sub-folder and re-scan; the folder always wins. |
| **Unassigned documents** | Transcripts, certificates, a DD-214, articles that no applicant could be matched to. | Glance at them; they are not scored. |
| **needs_ocr** | Scanned/photo files with no text layer. | Install OCR (§10) or review these by eye. They are *never* scored as zero silently. |
| **Duplicates** | Byte-identical files (e.g. `Resume (1).pdf`). | Nothing; one copy is kept. |

## 5. Run the shortlist (rules engine — free, offline, ~1 minute)

```powershell
python -m geospatial_screener run --input data/applications --output output
```

### 5.1 Read the outputs in this order

1. **`output/summary.md`** — how many candidates per recommendation and the top 25.
2. **`output/shortlist.xlsx` → *Ranked*** — filter on *Recommendation*, sort on *Score*. Columns include the
   five raw 1–10 dimension scores, stated years, leadership indicators (useful: this is a team-lead role),
   whether a cover letter exists, grouping confidence, and a link to the report.
3. **`reports/<candidate>.md`** — the SOW-format report with strengths quoted from the documents and
   questions for the interview, plus an *Evidence & Flags* appendix.
4. **`shortlist.xlsx` → *Needs Review*** — **do not skip this.** It lists everything the tool is unsure about:
   scanned files, low-confidence grouping, missing resumes, borderline scores (within 3 points of a cut-off),
   gate failures, prompt-injection text.

### 5.2 What the recommendation means

| Score | Recommendation | Meaning |
| --- | --- | --- |
| ≥ 85 | Highly Recommend | Strong, broad, applied evidence across the SOW |
| 70–84 | Recommend | Meets most requirements |
| 50–69 | Keep on Hold | Partial evidence — or capped by a **gate** (no Esri/QGIS, or no Python/R/SQL evidence), or no readable resume |
| < 50 | Reject | Little evidence **in the submitted documents**. It is a screening result, not a verdict on the person |

Candidates without a cover letter show: *"Cover letter not provided; score adjusted on a 90-point scale
re-normalized to 100%."* (the Stakeholder dimension is excluded and the other 90 points are scaled to 100).

## 6. Verify before you trust (15 minutes, do this once)

1. Pick **8–10 candidates you already have an opinion on** (a couple of obvious yeses, obvious nos, and some
   in between). Use `python -m geospatial_screener explain "Lastname"` to print a full report for each.
2. Check that (a) the quoted evidence is real and relevant, and (b) the ordering roughly matches your judgment.
3. If most of the pool lands in one band, adjust `thresholds` in the role's profile. If a skill you care
   about is under-weighted, adjust the rubric (§7). Re-run: files are cached, so a re-run takes seconds.

Good checks: *Is anyone strong ranked low?* Open their report → look at "Gaps". Usually they describe the work
in words the rubric lacks (add a term), or the file was scanned (see *Needs Review*).

## 7. Tune the criteria (no code needed)

Two kinds of file control everything:

* **`config/skill_library.yaml`** — the skill areas (terms and point values), the must-have checks (`gates:`), the defaults
  (thresholds, evidence factors, signals, Claude settings) and the interview-question bank.
* **`config/profiles/<role>.yaml`** — a small file per role: which areas, their weights, which gates, the title, years expected.

```yaml
# config/profiles/gis_analyst.yaml (abridged)
job: {title: "GIS Support Specialist / Analyst", applied_position: "GIS Support Specialist / Analyst"}
areas:
  - {id: enterprise_gis, weight: 30}
  - {id: spatial_coding, weight: 30}      # weights are rescaled to total 100
  - {id: data_integration, weight: 20}
gates: [esri_or_equivalent, programming]
signals: {min_years_expected: 5}
thresholds: {highly_recommend: 85, recommend: 70, hold: 50}      # optional per-role override
ignore_phrases: ['acme\s+corp']                                  # the employer's name never earns points
```

```yaml
# inside config/skill_library.yaml, one area
  remote_sensing:
    table_label: "Remote Sensing & Image Analysis"
    target_points: 26     # evidence points needed for 10/10 (raise = harder, lower = easier)
    terms:
      - {t: "image classification", p: 3, a: ["supervised classification", "obia"]}   # a: = aliases for the same term
      - {t: "automat*", p: 3}                                                        # * = any word ending
```

* **Reweight a role:** edit the `weight:` values in its profile.
* **Add a skill:** add a line under the right area in the library (`{t: "mapbox", p: 1}`).
* **New must-have:** add a block under `gates:` in the library, then list its id in the profile's `gates:`.
* **Scores too generous or too harsh overall:** change an area's `target_points`, or the thresholds.
* **Add an area:** copy an existing area, rename it, give it terms and questions (`questions:` at the bottom), then use it in a profile.
* **A one-off job-specific tool** (e.g. "Bentley Map"): add it as a custom keyword in the web app, or a `custom_areas:` block in the profile.

How the points work (so results are explainable): each distinct term earns its points once; a term used in a
real sentence about work (≥ 8 words, not a skills list) earns **full** points, a skills-list mention earns **60 %**,
a claim made only in the cover letter earns **70 %**, a term backed in two documents earns **+15 %**, and three or
more applied uses earn **+25 %**. Points are summed and mapped to 1–10 (`1 + 9 × points/target`, capped at 10).
**Calibrate:** the original GIS-analyst profile was tuned on a real pool of applications; the other roles ship with
sensible starting targets and thresholds, but they are estimates. Score a few applicants you know (§6) and adjust.

## 8. Optional: let Claude read the promising candidates (hybrid)

Keyword scoring is fast and transparent but can miss someone who describes the same work in different words.
The `hybrid` engine runs rules on everybody and asks Claude to read candidates at or above a rule-score cutoff
(`hybrid.llm_min_rule_score`, default 35) and everyone on *Hold* with a resume.

### 8.1 Privacy — read before using

* Redacted text of the application is sent to the Anthropic API. E-mail, phone, street address, ZIP, SSN-like
  numbers, DOB lines, social/URL links and **the candidate's name** are removed first.
* Resumes can still contain other personal information (employers, schools, locations). **Check that your
  organisation's policy and the applicants' privacy notice allow third-party processing.** If in doubt, use `rules` only.
* That is why the tool refuses to call the API unless you pass `--allow-llm` (or set `llm.enabled: true`).

### 8.2 Run it

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."          # your key; never put it in a file in the repo
python -m geospatial_screener run --input data/applications --output output --engine hybrid --allow-llm --limit 20
```

* `--limit 20` is a **pilot** (first 20 candidates). Check `output/run_log.json` for token usage, compare the
  ⚑ *engines disagree* flags, then run without `--limit`.
* Rough cost guide: ~6–10k input tokens and ~2–4k output tokens per candidate. With the default model that is
  on the order of **5–7 US cents per candidate**; `run_log.json` shows actual tokens. Results are cached
  by content, so re-running costs nothing unless the files, model, or rubric change.
* The model's raw 1–10 scores are used, but **totals, thresholds, gates, and the 90-point re-normalization are
  computed by the tool**. Every quote the model gives is checked against the documents; quotes that are not
  found verbatim are flagged.
* If a call fails, the candidate keeps the rules score and carries a flag. Nothing is lost.
* Change the model or depth in `config/skill_library.yaml → llm` (`model`, `effort`).

## 9. Make the decision

A workable routine for 300 applications:

1. Filter *Ranked* to **Highly Recommend** and **Recommend** (typically 15–25 % of the pool). Read each report’s
   *Strengths* and the quoted evidence. Mark who gets an interview.
2. Work through **Needs Review**: borderline scores, *Hold* candidates with gates, scanned files. Rescue anyone
   who is better than the tool saw.
3. Spot-check ~10 **Reject**s with the highest *Leadership lines* or *Years* — they may describe senior
   experience in unusual words. If you find misses, add terms (§7) and re-run.
4. Use the generated *Technical Interview Focus Areas* as the starting point for each interview.

## 10. OCR for scanned files (optional)

Scanned PDFs and photos have no text. To read them:

```powershell
winget install UB-Mannheim.TesseractOCR      # Windows (macOS: brew install tesseract)
pip install pytesseract pillow pypdfium2
```

Re-run `scan` — files flagged `needs_ocr` should now be `low` quality (text recovered; verify by eye).
OCR is slower, so use `--no-ocr` to skip it.

## 11. Blind screening

```powershell
python -m geospatial_screener run --input data/applications --output output --blind
```

Reports, the workbook, and the summary use IDs (`C-0042`) and file aliases (`resume-1`); real names and files
appear only in `output/id_map.csv`. Reveal names after you have chosen your shortlist.

## 12. Re-using the tool for another job

See §3a: use a preset (`--profile`), build criteria from the posting (`--job-description`), or save a profile with
`build-profile --save` and edit it. The Claude prompt is generated from the active criteria, so it always matches the
job you are screening for.

## 13. Command reference

| Command | Purpose |
| --- | --- |
| `profiles` | List the role presets and skill areas |
| `build-profile posting.txt` | Show the criteria a job description implies (`--organization`, `--save file.yaml`) |
| `scan` | Dry run: types, quality, grouping. `--list` prints every candidate |
| `run` | Full pipeline. `--engine rules\|llm\|hybrid`, `--allow-llm`, `--blind`, `--limit N`, `--only TEXT`, `--top N`, `--max-llm N`, `--no-ocr`, `--workers N` |
| `explain "name"` | Print one candidate's rules report to the terminal |

Common options: `--input`, `--output`, `--config` (profile YAML), `--profile` (preset id), `--job-description` (text file), `--organization`.

## 14. Troubleshooting

| Symptom | Fix |
| --- | --- |
| *"Input folder not found"* | Create `data/applications` or pass `--input` |
| Two people merged into one candidate | Put each person's files in a sub-folder and re-scan; the folder always wins |
| One person split into two | Usually the cover letter lacks name/e-mail. Move it into that person's folder |
| Strong candidate scored low | Open the report → *Evidence by dimension*. Add the missing vocabulary (§7), or check for `needs_ocr` |
| Everyone scores high/low | Re-tune `target_points` or `thresholds` (§6–7) |
| `.doc` files poorly read | Install `antiword`, or save them as `.docx` |
| *"LLM engine requested but not allowed"* | Add `--allow-llm` after reading §8.1 |
| Excel says the CSV looks odd | Open `shortlist.xlsx` instead; the CSV is UTF-8 with BOM |

## 15. Publishing this project to GitHub safely

Run these yourself when you are ready (the assistant does not push):

```powershell
cd geospatial-applicant-screener
git init
git add .
git status          # CHECK: no PDFs/DOCX, no data/ or output/ folders listed
git commit -m "Geospatial applicant screener"
```

Then create the repository on GitHub and push. Checklist before pushing:

* `git status` shows **only** code, config, docs, tests, and `examples/` text files.
* No API keys anywhere (use the `ANTHROPIC_API_KEY` environment variable only).
* The parent folder that holds the real applications is **outside** the repository (this project sits in its
  own sub-folder for exactly this reason).
* Consider making the repository private if your profiles hold your organisation's internal rubric.
* To put the app online, continue with [DEPLOYMENT.md](DEPLOYMENT.md).

## 16. Limits and responsible use

* The tool evaluates **what is written**. It cannot verify claims, read links (GitHub/portfolio sites), or
  judge quality of work.
* Keyword scoring favours people who use standard GIS vocabulary and write in English. That is why the *Needs Review*
  list and the hybrid engine exist; use them.
* It deliberately does not score school, location, employment gaps, name, or photos. Eligibility items in the
  posting (citizenship, clearance, location) are for HR to check separately.
* Keep a record (the `output/` folder and `run_log.json`) of what rubric and version produced the shortlist;
  it supports a consistent, defensible process. A person must make and own the final decision.
