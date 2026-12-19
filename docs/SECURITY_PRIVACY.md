# Security and privacy

This app handles names, e-mail addresses and employment histories. This page says what it does about that, what it does **not**
do, and what you must do yourself before offering it to the public. It is engineering guidance, not legal advice.

## 1. What is stored

| Data | Where | Kept until |
| --- | --- | --- |
| Account: name, e-mail, role, organization, scrypt password hash, hashed recovery code, consent version + time | SQLite (`SCREENER_DB`, default `data/accounts.db`) | the user deletes the account |
| Job seeker (only if they press *Save*): per-area scores, missing rubric skills, role title, date; ticked learning items | same database | account deletion (cascade) |
| Security log: time, event type, internal account number (no name or e-mail) | same database | account link removed on deletion |
| **Resume / cover letter / portfolio files and extracted text** | **never stored** - processed in memory or a temp folder deleted when scoring ends | end of the request |
| Employer's applicant list and scores | browser session (`st.session_state`) only | tab closed, sign-out, 30-min idle timeout, or *Clear* |

## 2. Controls in the code

| Risk | Control | Where |
| --- | --- | --- |
| Stolen database | scrypt (N=2^14, r=8, p=1) with a random 16-byte salt per secret; passwords and recovery codes are never stored readable | `accounts.hash_secret` |
| Weak passwords | 10+ characters, common-password and e-mail-name checks, mixed-character rule | `accounts.check_password` |
| Password guessing | per-account lockout (5 failures → 15 min), 0.8 s delay on failure, identical message for unknown e-mail and wrong password, constant-time compare | `accounts.authenticate` |
| Account enumeration | registration says "could not create" for duplicates; sign-in/reset messages are generic | `accounts.register` |
| No e-mail server for resets | one-time **recovery code** shown once at sign-up; resetting issues a new one | `accounts.reset_password` |
| Open sign-ups by competitors/bots | optional `EMPLOYER_INVITE_CODE`; `ALLOW_SIGNUPS=false` closes registration | `auth.py` |
| Session left open | idle sign-out (default 30 min, `SESSION_IDLE_MINUTES`); sign-out wipes all session data; signing in clears any previous person's data | `accounts_ui.py` |
| Role confusion | the page list is built from the account's role; job seekers never receive employer pages | `streamlit_app.py` |
| Consent and transparency | registration requires accepting the Privacy Notice + Terms; version and timestamp stored; employers get a ready-made **applicant notice** | `legal.py` |
| Access / portability / erasure | *Account → Privacy & data*: download everything as JSON; delete account (password required) | `accounts.export_data`, `delete_account` |
| Data minimisation | resumes never persisted; saved assessments hold scores and rubric terms only | `learning.slim_gaps` |
| Injection / XSS | applicant text is escaped before display; instructions inside resumes are treated as data and flagged | `render.esc`, `llm.py` |
| Third-party AI | off unless a key is set; per-run consent tick; names/e-mail/phone/address redacted first | `redact.py`, `llm.py` |
| Cross-site request forgery | Streamlit XSRF protection enabled in `.streamlit/config.toml` | config |
| Hiring fairness | blind mode (IDs instead of names); every decision is advisory with quoted evidence; a person decides | `store.py`, docs |

## 3. Known limits (read before going live)

1. **Ephemeral disk on free hosts.** Streamlit Community Cloud and Hugging Face free Spaces can reset local files on restart, which would delete
   the accounts database. For anything beyond a demo, mount persistent storage (Docker volume, Hugging Face persistent storage) or move the user table to a
   managed database (Postgres/Supabase). The code touches the database only through `geospatial_screener/accounts.py`, so this is a contained change.
2. **No e-mail verification.** Anyone can register with any address. Add SMTP/transactional e-mail (verification link, password reset link) before you rely on e-mail as identity.
3. **No IP-level rate limiting or CAPTCHA.** Lockout is per account. Put the app behind a reverse proxy / WAF (Cloudflare, nginx) if exposed to the open internet.
4. **No MFA / SSO.** Plan SAML/OIDC (Okta, Google Workspace, Entra ID) for business customers.
5. **A page reload signs the user out** (the session lives in server memory by design; no cookies hold credentials).
6. **HTTPS is provided by the host.** Never run it over plain HTTP outside localhost.
7. **Dependencies:** run `pip-audit` (or Dependabot) regularly; pin versions for production.
8. **Templates, not legal text.** `streamlit_ui/legal.py` is a template. Have counsel add the operator name, contact, jurisdiction-specific rights (GDPR/UK GDPR, CCPA/CPRA, Nepal's Privacy Act, etc.),
   retention rules, sub-processor list (hosting provider, Anthropic if enabled) and, where required, a data-processing agreement for employer customers.
9. **Automated-decision rules.** Some jurisdictions (EU GDPR art. 22, NYC Local Law 144, Illinois AI Video Interview Act, the EU AI Act's "high-risk" employment category) regulate
   automated screening. Keep a human decision-maker, keep the applicant notice, and check whether a bias audit applies to your customers.

## 4. Launch checklist

- [ ] Deploy on HTTPS; restrict viewers at the platform level during testing.
- [ ] Set `EMPLOYER_INVITE_CODE` (or `ALLOW_SIGNUPS=false`) while piloting.
- [ ] Persistent storage for `SCREENER_DB`; back it up; test restore.
- [ ] Replace placeholders in `legal.py`; legal review.
- [ ] Add e-mail verification and password-reset e-mail; add MFA/SSO for employers.
- [ ] Set up error monitoring that does **not** log request bodies or uploaded text.
- [ ] Run `pytest` and `pip-audit`; try registering, locking out, resetting, exporting and deleting an account by hand.
- [ ] Agree a retention and breach-response procedure; name a contact for privacy requests.
