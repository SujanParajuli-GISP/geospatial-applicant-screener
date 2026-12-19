# Product roadmap - from tool to service

GeoScreen serves two audiences that feed each other: **employers** in the geospatial industry who need to shortlist consistently, and **job seekers** who want to
know where they stand and how to improve. The same scoring engine and skill library power both.

## Today
| For employers | For job seekers |
| --- | --- |
| 18 role presets + job-description builder + custom criteria | Resume check against any preset or a pasted posting |
| Dashboard, kanban pipeline, applicant detail with every metric and quoted evidence | Match score, strengths, per-skill gaps, resume-writing fixes |
| Blind mode, Excel/CSV/report export, applicant-notice template | Learning plan: resources from Sujan Parajuli's Resources/Projects/GitHub, the isaac.earth skills catalog and Spatial Thoughts-style career paths; YouTube searches and channels; progress tracker |
| Accounts, roles, invite code, privacy tools | Accounts, saved scores only, export/delete |

## Next (suggested order)
1. **Trust:** e-mail verification, password-reset e-mail, MFA, audit-log viewer for employer admins.
2. **Multi-tenant organizations:** several recruiters per company, shared criteria library, saved shortlists (persisted with retention timers).
3. **Postgres + object storage** instead of SQLite; background jobs for large batches.
4. **Applicant-facing apply links:** employers publish a posting; applicants apply and see their own gap report (with employer-controlled visibility).
5. **Billing and plans:** free applicant tier; per-seat or per-posting employer plans (Stripe), usage limits for the optional AI review.
6. **Calibration studies:** compare scores with real hiring outcomes (with consent), tune weights per role, publish an adverse-impact report.
7. **Catalog growth:** link checker for `config/learning_resources.yaml`, per-resource ratings, verified video lists per skill, certification tracks (GISP, Esri, ASPRS).
8. **Integrations:** ATS exports (Greenhouse, Lever), SSO, API access.

## Business notes
* Differentiators: geospatial-specific skill library (25 areas, 18 roles), explainable evidence rather than a black-box score, and the applicant-side learning loop.
* Keep the "screening aid, not a decision" stance in marketing and contracts.
* Learning links point to third-party sites; review them periodically and respect each source's terms. The isaac.earth catalog is published under Apache-2.0 (per its footer).
