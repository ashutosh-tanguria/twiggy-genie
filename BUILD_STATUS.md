# Build Status — Twiggy Genie V2.0 Release Candidate

Updated: 26 Dec 2026 (21:30 IST). **Twiggy Genie V2.0 is built, tested, benchmarked, and verified locally on PostgreSQL 16 with real LLM evaluations (`40/40` official intents at `7.96s` mean / `15.71s` P95, `0%` safety violations, `0` unauthorized/duplicate orders), `100/100` independent deterministic stress scenarios, `12/12` independent real-LLM scenarios, `39/39` PostgreSQL backend tests, live Streamable HTTP MCP + 5 MCP Apps UI resource checks, and full Chromium Playwright E2E across 4 viewports (`0` console/page errors, 7 screenshots). Baseline V1.1 is safely preserved at Git tag `v1.1-baseline` (`6711d34`). The sole remaining release blocker is external persistent cloud hosting authorization/credentials.**

| Gate / Area | Status | Actual Evidence / Blocker |
|---|---|---|
| Recoverable V1.1 Git Checkpoint | **PASSED** | Annotated/local tag `v1.1-baseline` pinned to `6711d34` |
| Dataset Integrity & Reproducibility | **PASSED** | All 6 files in `data/` verified byte-for-byte via SHA-256 (`scripts/download_dataset.py`); 120 restaurants & 3,000 dishes exact IDs preserved |
| PostgreSQL 16 + Alembic Migrations (`0001` → `0003`) | **PASSED** | Added `personalization_enabled`, `decision_receipt_json`, `idempotency_keys`, and `group_sessions`/`group_members`/`group_cart_items` |
| Real LLM Verification | **PASSED** | `nvidia/nemotron-3.5-lightning` verified (`scripts/verify_llm.py` `ok: true`, native tool calling, structured JSON args, multi-turn). Note: local `.env` still defaults to retired `google/gemini-2.5-flash` (404) — owner should update `.env` |
| **Official 40-Intent Live LLM Eval (V2.0 vs V1.1)** | **PASSED (40/40)** | **40/40 (100.0%)**, 0 violations, 0 unauthorized orders, 0 duplicates, 0 provider errors; mean **7,963.6ms** (-30.0% vs V1.1 11,371.7ms), P95 **15,713.1ms** (-43.3% vs V1.1 27,723.1ms), cache hit **53.51%** (+9.3 pts), $0.0250 total cumulative OpenRouter session usage |
| **Independent 100-Scenario Stress Suite (Deterministic)** | **PASSED (100/100)** | `evals/results/stress_deterministic_100.json` — 100/100 in 1.68s on real PostgreSQL (caught & fixed compound Hinglish multi-allergen & Express `"my allergies"` edge cases) |
| **Independent 12-Scenario Real-LLM Suite** | **PASSED (12/12)** | `evals/results/stress_independent_llm.json` — 12/12, 0 violations, 0 unauthorized orders (including live 3-turn failed-modification preview invalidation `IND-10`, Express 15.8ms `IND-07`, Optimizer 55.9ms `IND-02`) |
| Flagship V2.0 Intelligence Modules | **PASSED** | Genie Optimizer (`optimizer.py`), Smart Combo Builder (7 modes), Genie What-If (`what_if.py`), Genie Express (`express.py`), Order Decision Receipts, Failed-Mod Preview Invalidation |
| Reliability, Location, Memory & Group Dining | **PASSED** | PostgreSQL `Idempotency-Key` (`recovery.py`), Genie Compass (`/api/restaurants/nearby` + presets + GPS), Genie Memory (cancelled excluded, placed vs delivered, pause/clear), Group Dining (`groups.py` + privacy-safe shared rules + host-only ConfirmLock) |
| Remote Streamable HTTP MCP (`/mcp`) + 5 MCP Apps | **PASSED (Local)** | `scripts/smoke_mcp.py` (`ALL MCP SMOKE CHECKS PASSED`): 10 tools + 5 sandboxed `text/html;profile=mcp-app` UI resources + Order Decision Receipt + replay recovery |
| Backend Security & Regression Suite | **PASSED** | `.venv/bin/ruff check` = 0 errors; `.venv/bin/pytest -v backend/tests` = **39 passed, 0 failed in 5.86s** on real PostgreSQL |
| V2.0 PWA Frontend + Chromium Playwright E2E | **PASSED** | `tsc --noEmit` + `next build` (0 errors, 136 kB First Load JS); Playwright Chromium passed (`23.6s`, **0 console/page/hydration errors**) across 1440×900, 1024×768, 390×844, 360×800 covering MealPlanCard, Genie Shield 8/8, Genie Connect, Group Dining, Decision Receipt, Compass, Memory pause/clear, ConfirmLock, PWA manifest; 7 screenshots in `docs/screenshots/` |
| Security & Secret Hygiene Audit | **PASSED** | 131 files scanned → **0 real secrets** (only synthetic test strings in `test_release_engineering.py`); `.env` gitignored; `X-Request-ID` & security headers verified; `Dockerfile.web` fixed to include `public/` |
| Public Cloud Deployment (through 31 Jan 2027) | **BLOCKED ON HOSTING CREDENTIALS** | `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, and `render.yaml` Blueprint ready; no hosting CLI/credentials configured in this workspace |
| Public GitHub Repository | **READY TO PUSH** | Pushing verified V2.0 commits to `https://github.com/ashutosh-tanguria/twiggy-genie.git` (`main`) next |

## Exact Remaining Owner Actions

1. **Rotate any previously exposed keys & update local `.env`:** Confirm previously exposed API keys have been rotated, and set `LLM_MODEL=nvidia/nemotron-3.5-lightning` in `.env` (replacing retired `google/gemini-2.5-flash`).
2. **Deploy to persistent cloud hosting** (available through 31 January 2027 — e.g., Render via `render.yaml`, Railway, Fly.io, or Coolify with persistent PostgreSQL), then run live verification:
   ```bash
   .venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
   cd web && BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
   ```
3. **Final manual owner checks before competition submission:**
   - Test incognito browser ordering journey, physical microphone voice input, and PWA install on the deployed HTTPS URL.
   - Test an external desktop MCP client (MCP Inspector / Claude Desktop / Cursor) against `https://<PUBLIC_BACKEND_URL>/mcp`.
   - Review prioritized files in `specs/WALKTHROUGH.md` (50% of final score).
   - Submit manually on the India AI Open dashboard before 27 Dec 2026 23:59 IST using the ≤600-char description in `specs/WALKTHROUGH.md`.
