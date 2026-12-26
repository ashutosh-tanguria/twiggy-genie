# Build Status — Twiggy Genie V3.0 Production Edition

Updated: 26 Dec 2026 (22:15 IST). **Twiggy Genie V3.0 is built, hardened, benchmarked, and verified locally on PostgreSQL 16 with real LLM evaluations (`40/40` official intents at `5.03s` mean / `12.15s` P95, `0%` safety violations, `0` unauthorized/duplicate orders), `100/100` deterministic stress scenarios, `12/12` independent real-LLM scenarios (`5.50s` avg), `48/48` PostgreSQL tests, `50-VU` concurrent load testing (`85/85` atomic orders across 255 simultaneous placement races, `0` duplicates, `0` errors), isolated PostgreSQL backup/restore verification, `6/6` programmatic MCP Apps + scoped token checks, and full Chromium Playwright E2E across 4 viewports (`0` console/page errors). Recoverable checkpoints are preserved at tags `v1.1-baseline` (`6711d34`) and `v2.0-baseline` (`7ab40a8`). The sole remaining release blocker is external persistent cloud hosting authorization/credentials.**

| Gate / Area | Status | Actual Evidence / Blocker |
|---|---|---|
| Recoverable Checkpoints (`v1.1-baseline`, `v2.0-baseline`) | **PASSED** | Tags `v1.1-baseline` (`6711d34`) and `v2.0-baseline` (`7ab40a8`) preserved |
| Dataset Integrity & Reproducibility | **PASSED** | All 6 files in `data/` SHA-256 verified (`scripts/download_dataset.py`); 120 restaurants / 3,000 dishes exact IDs intact |
| PostgreSQL 16 + Alembic Migrations (`0001` → `0004`) | **PASSED** | `0004_v3_0_production` adds Food Passport columns/snapshots, Autopilot `saved_meal_plans`, `mcp_access_tokens`, `recovery_events` |
| **Official 40-Intent Live LLM Eval (V3.0)** | **PASSED (40/40)** | **40/40 (100.0%)**, 0 violations, 0 unauthorized, 0 duplicates, 0 provider errors; mean **5,031.9ms** (-36.8% vs V2.0), P95 **12,149.4ms**, cache hit **55.47%** (`evals/results/eval_results.json`) |
| **Independent 100-Scenario Stress Suite** | **PASSED (100/100)** | `evals/results/stress_deterministic_100.json` — 100/100 in 4.05s on real PostgreSQL |
| **Independent 12-Scenario Real-LLM Suite** | **PASSED (12/12)** | `evals/results/stress_independent_llm.json` — 12/12, avg **5,498.9ms**, 0 violations, 0 unauthorized |
| **Backend & V3.0 Adversarial Test Suite** | **PASSED (48/48)** | `.venv/bin/ruff check` = 0 errors; `.venv/bin/pytest -v backend/tests` = **48 passed, 0 failed in 8.01s** on real PostgreSQL |
| V3.0 Flagship Modules | **PASSED** | Food Passport, Pareto-frontier Genie Negotiator, Advanced What-If, Genie Autopilot (never auto-orders), Genie Rescue, Genie Trust, Scoped MCP, Group Dining Hardening, Provider Isolation, OTel Observability, Hindi Devanagari rules |
| **Independent MCP Apps & Scoped MCP Verification** | **PASSED (Local SDK)** | `scripts/smoke_mcp.py` (`ALL MCP SMOKE CHECKS PASSED`) + `scripts/verify_mcp_apps.py` (`6/6` programmatic checks passed; desktop GUI host requires manual verification post-deploy) |
| **Reproducible Load Testing (10/25/50 VUs)** | **PASSED** | `evals/results/load_test_v3.json`: 765 total reqs, up to 104.1 RPS, **85/85 atomic orders** across 255 simultaneous confirmation races, **0 duplicate orders**, **0 errors**, **0 constraint violations** |
| **PostgreSQL Backup & Isolated Restore** | **PASSED** | `VERIFY_RESTORE=1 ./scripts/backup_restore.sh` restored 120 restaurants, 3,000 dishes, `0004_v3_0_production` cleanly into isolated schema (caught & fixed PG17→PG16 `transaction_timeout` restore error) |
| **CI/CD Pipeline** | **ADDED** | `.github/workflows/ci.yml` — deterministic PostgreSQL 16 + Ruff + Pytest + 100-stress + secret scan + Next.js typecheck/build (0 secrets required) |
| **Next.js 15 V3.0 PWA + Chromium Playwright E2E** | **PASSED** | `tsc --noEmit` + `next build` (0 errors, 140 kB First Load JS); Playwright passed (34.6s, 0 console/page errors across 4 viewports) |
| **Security & Secret Hygiene Audit** | **PASSED (with notes)** | 163 workspace files + Git history → **0 real secrets**. `npm audit --omit=dev` shows 2 build-time transitive `postcss` advisories in Next 15.5.31 (documented honestly) |
| **Public Cloud Deployment (through 31 Jan 2027)** | **BLOCKED ON HOSTING CREDENTIALS** | `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, and `render.yaml` (`/readyz`) ready; no hosting CLI/credentials configured in workspace |

## Exact Remaining Owner Actions

1. **Confirm secret rotation & local `.env` model:** Confirm previously exposed API keys from earlier sessions were rotated, and update `.env` `LLM_MODEL=nvidia/nemotron-3.5-lightning` (replacing retired `google/gemini-2.5-flash`).
2. **Deploy to persistent cloud hosting** (available through 31 January 2027 — e.g., Render via `render.yaml`, Railway, Fly.io, or Coolify with persistent PostgreSQL), then run live verification:
   ```bash
   .venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
   .venv/bin/python scripts/verify_mcp_apps.py --base-url https://<PUBLIC_BACKEND_URL>
   cd web && BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
   ```
3. **Final manual owner checks before competition submission:**
   - Test incognito browser ordering journey, physical microphone voice input, and PWA install on the live HTTPS URL.
   - Test an external desktop MCP client (MCP Inspector UI / Claude Desktop / Cursor) against `https://<PUBLIC_BACKEND_URL>/mcp`.
   - Review prioritized files in `specs/WALKTHROUGH.md` (50% of final score).
   - Tag `v3.0` after public deployment passes, and submit manually on the India AI Open dashboard before **27 Dec 2026 23:59 IST** using the ≤600-char description in `specs/WALKTHROUGH.md`.
