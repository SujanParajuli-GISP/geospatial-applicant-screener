# Hosting the screener online (Streamlit)

This guide puts the app on the web the same way as an app like `https://your-app.streamlit.app`.
The hosted app is `streamlit_app.py`; everything it needs is in this repository.

> **Read this first — applicant data is personal data.** A Streamlit link works for anyone who has it. Before you
> upload real applications: (1) set an app password (§4), (2) restrict who can open the app (§5), (3) check your
> organisation's rules for sending applicant data to a third-party host and, if you use Claude, to Anthropic (§9).
> If in doubt, keep real applicants on your own computer (`streamlit run streamlit_app.py`) and use the hosted app only
> with sample data or for demos.

## 1. What gets deployed

| File | Purpose |
| --- | --- |
| `streamlit_app.py` | App entry point (the file you choose when deploying) |
| `streamlit_ui/`, `geospatial_screener/`, `config/` | The app, the scoring engine, the skill library and role presets |
| `requirements.txt` | Python packages (installed automatically) |
| `packages.txt` | System packages: `tesseract-ocr` (scanned CVs) and `antiword` (old `.doc` files) |
| `.streamlit/config.toml` | Theme and server settings |
| `.streamlit/secrets.toml.example` | Shows the secrets you need (the real `secrets.toml` is git-ignored) |
| `Dockerfile` | For container hosts (§8) |

The app is **stateless**: it has no database, files are processed in memory and discarded, and results live only in the
visitor's browser session. Nothing about applicants is stored on the server.

## 2. Test it locally first

```powershell
pip install -r requirements.txt
copy .streamlit\secrets.toml.example .streamlit\secrets.toml     # then edit EMPLOYER_INVITE_CODE
streamlit run streamlit_app.py
```

Open http://localhost:8501, sign in, click **Load sample applicants** on the dashboard, then explore **Pipeline** (kanban board and applicant detail), **Add applicants** and **Job criteria**.

## 3. Deploy on Streamlit Community Cloud (free)

You need a GitHub account and a Streamlit Community Cloud account (sign in at https://share.streamlit.io with GitHub).

1. **Put the project on GitHub** (you run these; nothing is pushed for you). From the project folder:
   ```powershell
   git init
   git add .
   git status        # CHECK: no resumes, no data/ or output*/ folders, no secrets.toml
   git commit -m "Geospatial Applicant Screener"
   git branch -M main
   git remote add origin https://github.com/<you>/geospatial-applicant-screener.git
   git push -u origin main
   ```
   Make the repository **private** if it contains an internal rubric. Streamlit Community Cloud can deploy from private
   repositories once you authorise it.
2. In Streamlit Community Cloud click **Create app** → *Deploy a public app from GitHub* (or *Deploy from an existing repo*).
3. Choose the repository, branch `main`, and **Main file path** `streamlit_app.py`.
4. Click **Advanced settings**:
   * **Python version:** 3.12 (3.11–3.13 also work).
   * **Secrets:** paste the contents of your secrets (see §4). Do this *before* the first deploy so the app is never
     briefly open without a password.
5. Pick an **App URL** (subdomain) and click **Deploy**. The first build takes a few minutes while packages install.
6. Open the app, create an account, sign in, and run the sample data (`examples/` in the repository) to confirm it works.

**Updating:** push a commit to `main` and the app redeploys automatically. **Logs:** *Manage app* (bottom-right) → logs.
**Sleep:** free apps sleep after a period of inactivity; the next visitor sees a "wake up" button and waits a few seconds.

## 4. Secrets and settings

In *App settings → Secrets* (TOML):

```toml
EMPLOYER_INVITE_CODE = "a-long-random-code"      # employers need it to register (recommended while piloting)
# ALLOW_SIGNUPS = "false"                          # close registration
# SCREENER_DB = "/data/accounts.db"                # persistent path for the accounts database
# Optional: enables the Claude second opinion. Use a key created for this app with a spending limit.
ANTHROPIC_API_KEY = "sk-ant-..."
```

* The app shows only the sign-in / register screen until a person signs in. Accounts live in SQLite (`SCREENER_DB`). **On free hosts the disk can be reset on restart** - use persistent storage for real use (see `docs/SECURITY_PRIVACY.md` §3).
* Without `ANTHROPIC_API_KEY` the app runs fully on the offline rules engine and never contacts Anthropic.
* Locally, the same names work as environment variables (`$env:EMPLOYER_INVITE_CODE = "..."`).
* **Never** commit secrets; `.streamlit/secrets.toml` is in `.gitignore`.

## 5. Who can open the app

Use **both** layers for real applicant data:

| Layer | How | Protects against |
| --- | --- | --- |
| Accounts + invite code | register/sign-in, `EMPLOYER_INVITE_CODE` (§4) | Anyone who is sent the URL |
| Platform sharing | App → **Share** → set the app to private / specific viewers (they sign in with their email). Check the current options and limits for your plan on that screen | The page being reachable at all |

Share the password through a different channel from the link, and rotate it (edit the secret, the app restarts) when a
colleague leaves the hiring panel.

## 6. Limits to plan for

* **Memory/CPU:** Community Cloud apps share modest resources (about 1 GB RAM). Ranking ~100 files at once is fine;
  for 300+ large PDFs run in two or three batches, or run the screener on your own computer / a container host (§8).
* **Upload size:** 200 MB per file (`.streamlit/config.toml`). One ZIP of many files counts as one file.
* **Runtime:** a batch of 300 files with the offline engine takes about a minute locally; scanned pages with OCR take longer.
* **No saved history:** results vanish when the browser tab closes. Use the **Download** buttons (Excel, CSV, report ZIP).
* **Claude costs:** hybrid mode sends only the top candidates (a slider caps how many). Set a monthly spending limit on the
  API key; the password prevents strangers from spending your credits.

## 7. Alternative: Hugging Face Spaces (free, private spaces possible)

1. Create a Space → SDK **Streamlit** (visibility **Private** for applicant data).
2. Upload the repository files. Add this front-matter block at the very top of the Space's `README.md`:
   ```yaml
   ---
   title: Geospatial Applicant Screener
   sdk: streamlit
   app_file: streamlit_app.py
   python_version: "3.12"
   ---
   ```
3. Add `EMPLOYER_INVITE_CODE` (and optionally `ANTHROPIC_API_KEY`) under *Settings → Variables and secrets*.
4. `packages.txt` is honoured, so OCR works.

## 8. Alternative: containers (Render, Railway, Fly.io, Google Cloud Run, Azure Container Apps, your own server)

```bash
docker build -t geospatial-screener .
docker run -p 8501:8501 -e EMPLOYER_INVITE_CODE="a-long-random-code" -e SCREENER_DB=/data/accounts.db -v screener-data:/data geospatial-screener
```

Most platforms build the `Dockerfile` directly from your GitHub repository; set `EMPLOYER_INVITE_CODE`, `SCREENER_DB` (and optionally
`ANTHROPIC_API_KEY`) as environment variables / secrets, and the platform's `PORT` is picked up automatically.
Put the service behind HTTPS (all of the platforms above do this by default). For stricter control (single sign-on,
IP allow-lists, data residency) host it inside your organisation's cloud account or network.

## 9. Responsible-use and compliance checklist

- [ ] **Data handling:** HR/legal has approved uploading applicant documents to the chosen host (and, if used, to Anthropic).
      Claude only receives *redacted* text (no e-mail, phone, address, name, links) and only after the user ticks a confirmation.
- [ ] **Applicant notice:** your privacy notice tells applicants that software assists screening, if your policy or the law requires it.
- [ ] **Human decision:** a person reviews every result and owns every decision. The app says so on every page and report.
- [ ] **Regulation:** some places regulate automated tools that assist hiring (for example New York City Local Law 144 on automated
      employment decision tools, and the EU AI Act, which treats AI used in recruitment as high-risk). Ask your legal/HR team
      whether this tool, used as a screening aid, falls under any rule that applies to you (notices, bias audits, records).
- [ ] **Criteria on file:** download the criteria YAML (Job criteria page) and keep it with the shortlist so the basis is documented.
- [ ] **Retention:** the hosted app keeps nothing; downloaded files (Excel/ZIP) are your records, handle them like any applicant file.

## 10. Troubleshooting

| Symptom | Fix |
| --- | --- |
| *ModuleNotFoundError* on deploy | Check the package is in `requirements.txt`; use *Manage app → Reboot* |
| Build fails on Python version | *App settings → Python version*: choose 3.12 |
| Scanned PDFs show "needs_ocr" | Confirm `packages.txt` is in the repo root and the app was rebooted |
| `.doc` files read badly | `antiword` comes from `packages.txt`; or ask applicants for `.docx`/PDF |
| Users disappear after a restart | The host reset local disk; point `SCREENER_DB` at persistent storage |
| Claude option missing | Add `ANTHROPIC_API_KEY` under Secrets (the `anthropic` package is already in `requirements.txt`) |
| Out-of-memory / app restarts during a batch | Split the upload into smaller batches, or run on your own machine or a larger container |
| Results disappeared | By design: nothing is stored server-side. Download results before closing the tab |
