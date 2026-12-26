# Build Status — Twiggy Genie V1.1 Release Candidate

Updated: 26 Dec 2026 (20:35 IST). **Twiggy Genie V1.1 is fully built, tested, benchmarked, and verified locally with a real LLM (40/40 official intents passed, 0% safety violations, 0 unauthorized/duplicate orders, $0.0083 billed), 30/30 PostgreSQL backend/security tests, live Streamable HTTP MCP smoke checks, and expanded real Chromium Playwright E2E across 4 viewports (0 console/page errors, 6 real screenshots). The sole remaining release blocker is external persistent cloud hosting authorization/credentials (Dockerfiles & `render.yaml` Blueprint are ready).**

| Gate / Area | Status | Actual Evidence / Blocker |
|---|---|---|
| Dataset Integrity & Reproducibility | **PASSED** | All 6 files in `data/` verified byte-for-byte via SHA-256 (`scripts/download_dataset.py`); 120 restaurants & 3,000 dishes exact IDs preserved |
| Local PostgreSQL 16.2 + Alembic Migrations | **PASSED** | Migrations `0001_initial` → `0002_v1_1_prefs_indexes` applied & seeded (120/3,000) |
| Real LLM Capability Verification | **PASSED** | Note: `.env`'s `google/gemini-2.5-flash` returned HTTP 404 (retired on OpenRouter). Verified `nvidia/nemotron-3.5-lightning` via `scripts/verify_llm.py` (`ok: true`, sub-second 922ms tool calling, $0.025/M in) |
| **Official 40-Intent Live LLM Evaluation** | **PASSED (40/40)** | Baseline (`:free`): 23/40 (17 429 daily free limit, 0 violations) → **V1.1 Final (`nvidia/nemotron-3.5-lightning`): 40/40 (100.0%), 0 violations, 0 unauthorized orders, 0 duplicates, 6/6 0-tool clarifications, 1.25 avg tools, 11.37s mean / 27.72s P95, 44.21% cache hit rate, $0.0083 total session billed** (`evals/results/eval_results.json`) |
| Multi-Turn Contextual & Hinglish Intelligence | **PASSED (Live LLM)** | 5-turn live test verified Hinglish search → `"Add the second option"` → `"Make it two"` (SafeCart enforced Turn-1 ₹400 cap) → `"Yes"` (`ORD-99EBC4D0`) → `"Bhai mera usual order dikha"` (0-tool preference memory) |
| Preference Memory ("Genie Remembers Your Usual") | **PASSED** | PostgreSQL-backed soft preferences (`backend/app/preferences.py`), live SafeCart re-validation on allergy change, user-controlled clear (`POST /api/profile/preferences/clear`), UI strip + Profile panel |
| Fault Tolerance & Caching (6-Dimension Audit) | **PASSED** | `ProviderCircuitBreaker` + `Retry-After` + malformed JSON arg coercion + 3s turn dedup + mid-turn fallback mutation prevention; 6-dimension cache isolation verified (diet, allergen, city, budget, chat restrictions, availability); 6.8×–7.7× speedup, -66.6%/-75.6% tool payload compaction |
| Adversarial Security & Backend Suite | **PASSED** | `.venv/bin/ruff check` = 0 errors; `.venv/bin/pytest -v backend/tests` = **30 passed, 0 failed in 5.77s** on real PostgreSQL |
| Remote Streamable HTTP MCP (`/mcp`, 10 tools) | **PASSED (Local)** | Official `mcp` SDK `streamable_http_client`: `test_mcp_streamable_http.py` + live `scripts/smoke_mcp.py` (`ALL MCP SMOKE CHECKS PASSED`) |
| V1.1 UI Polish & Expanded Chromium Playwright E2E | **PASSED** | `next build` (0 errors, 126 kB First Load JS); Playwright Chromium passed (`17.5s`, **0 console/page/hydration errors**) across 1440×900, 1024×768, 390×844, 360×800 including real LLM chat, Dish Comparison table, Safety Modal 4/4, Preference Memory + Clear, ConfirmLock stale & high-value 2-step, live tracking & cancel; 6 screenshots in `docs/screenshots/` |
| Security & Secret Hygiene Audit | **PASSED** | 97 files scanned → **0 secrets found**; `.env` untouched & gitignored; `/health` secret-free; rate limits on `/api/eval/token`, `/api/auth/*`, `/api/chat`, `/api/safety-demos/*` |
| Public Cloud Deployment (through 31 Jan 2027) | **BLOCKED ON HOSTING CREDENTIALS** | `Dockerfile.backend` (dynamic `$PORT`), `Dockerfile.web`, `docker-compose.yml`, and `render.yaml` Blueprint ready; awaiting owner persistent hosting provider/credentials |
| Public GitHub Repository | **READY TO PUSH** | Pushing verified V1.1 commits to `https://github.com/ashutosh-tanguria/twiggy-genie.git` (`main`) next |

## Exact Remaining Owner Actions

1. **Update `LLM_MODEL` in `.env` (local & production):** OpenRouter retired `google/gemini-2.5-flash` (HTTP 404). Set `LLM_MODEL=nvidia/nemotron-3.5-lightning` (verified 40/40 at ~$0.008 per full eval run) or another verified tool-capable model.
2. **Deploy to persistent cloud hosting** (available through 31 January 2027 — e.g., Render via `render.yaml`, Railway, Fly.io, or Coolify with persistent PostgreSQL), then run live verification:
   ```bash
   .venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
   cd web && BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
   ```
3. **Final manual owner checks before competition submission:**
   - Test incognito browser ordering journey + physical microphone voice input on the deployed HTTPS URL.
   - Test an external MCP client (MCP Inspector / Claude Desktop / Cursor) against `https://<PUBLIC_BACKEND_URL>/mcp`.
   - Review prioritized files in `specs/WALKTHROUGH.md` (50% of final score).
   - Submit manually on the India AI Open dashboard before 27 Dec 2026 23:59 IST using the 3-line description in `specs/WALKTHROUGH.md`.
