# RootLens Pre-deployment Security Review

## Result

**FAIL** — CSV formula injection requires remediation before deployment.

## Findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | `backend/app/services/report_exports.py` | 635-684 | Exported CSV cells can contain spreadsheet formulas (CSV formula injection). | 8/10 |

## Credential and environment-file checks

- No exposed API keys, database credentials, Redis credentials, JWT secrets, Brevo keys, or agent tokens were found in the staged or tracked files reviewed.
- Local private environment files exist at `backend/.env` and `frontend/.env.local`; they are untracked and ignored. Their values were not included in this report.

## Deployment and migrations

- Render deployment configuration uses externally configured secrets and generated JWT secrets.
- Alembic has one migration head: `20261203_0004`.
