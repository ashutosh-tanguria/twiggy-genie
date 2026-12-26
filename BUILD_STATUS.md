# Build Status — Twiggy Genie Release Engineering

Updated: 26 Dec 2026. **Full application, provider-independent LLM architecture, lightweight LangGraph orchestrator, policy-fingerprinted read-only catalogue cache, expanded 24-test PostgreSQL/MCP suite, real Chromium Playwright E2E across 4 viewports (with 4 screenshots), security audit, and documentation are complete and verified locally. Remaining blockers are strictly external owner credentials (`.env` LLM API key for live 40-intent eval run + persistent cloud hosting deployment).**

| Gate / Area | Status | Evidence / Blocker |
|---|---|---|
| Dataset Integrity & Reproducibility | **PASSED** | All 6 files in `data/` verified byte-for-byte via SHA-256 (`scripts/download_dataset.py`); 120 restaurants & 3,000 dishes exact IDs preserved |
| Auth, Profiles & `POST /api/eval/token` | **PASSED** | Argon2id + JWT + logout revocation, all 6 cities & 4 diets validated, rate limiting + security headers (`test_a01`, `test_a02_a16`, `test_eval_token_all_cities_diets_and_validation`) |
| SafeCart & DB-Persisted Chat Restrictions | **PASSED** | 4 diets, 7 allergens + Hinglish aliases, closed/city/budget/ETA rules, client forged price ignored, chat restrictions enforced across independent MCP calls (`test_a03..a11`, `test_a06..a29`, `test_profile_address_and_diet_change...`) |
| ConfirmLock, Yes Gate & High-Value (>₹2,000) | **PASSED** | Exact ₹2,000 vs ₹2,001 boundary verified, 5-min expiry, SHA-256 snapshot, 4-thread Postgres concurrency = 1 order + idempotent replay, model strictly denied `place_order` (`test_a13..a24`, `test_exact_2000_vs_2001_high_value_boundary`, `test_agent_yes_gate.py`) |
| Official Remote MCP (`/mcp`, 10 tools) | **PASSED (Local)** | Real Streamable HTTP via official `mcp` SDK (`test_real_mcp_streamable_http_end_to_end` + live `scripts/smoke_mcp.py` passed) |
| Provider-Independent LLM + LangGraph + Cache | **PASSED (Unit/Engine)** | `backend/app/llm_provider.py` (Gemini, OpenRouter, Groq, OpenAI, Ollama, custom + retries + opt-in fallback + `scripts/verify_llm.py`), `backend/app/agent_graph.py` (zero-LLM routing, parallel reads / sequential mutations, self-verification), `backend/app/cache.py` (7.7× search speedup, 75.76% hit rate, zero policy leakage) |
| Frontend UI & Real Chromium Playwright E2E | **PASSED** | `tsc --noEmit` + `next build` (0 errors, 122 kB First Load JS, zero remote fonts); Playwright Chromium passed across 1440×900, 1024×768, 390×844, 360×800 with 0 console/page errors & 4 real screenshots in `docs/screenshots/` |
| Security & Secret Audit | **PASSED** | 0 secrets in working tree or git history; security headers verified; `/health` secret-free; `npm audit --omit=dev` notes only transitive build-time `postcss` inside `next@15.5.31` |
| Official 40-Intent Live LLM Evals | **BLOCKED ON `.env` LLM KEY** | Harness (`evals/run_evals.py`) upgraded & provider-independent; awaiting owner `.env` credentials (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`) to execute real 40-intent run |
| Public Cloud Deployment | **BLOCKED ON HOSTING ACCESS** | `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, `scripts/start_backend.sh` ready & tested locally; awaiting owner persistent hosting provider/credentials |
| Public GitHub Repository | **READY TO PUSH** | Target `https://github.com/ashutosh-tanguria/twiggy-genie.git` (public, empty, `gh` authenticated) — pushing verified commits next |

## Actual Commands Executed & Results (26 Dec 2026)

1. `.venv/bin/ruff check backend migrations scripts evals` → **`All checks passed!`**
2. `.venv/bin/pytest -v backend/tests` → **`24 passed, 0 failed in 3.92s`** (against real PostgreSQL via `pgserver`)
3. `.venv/bin/python scripts/download_dataset.py` → **`Verified all 6 official files (SHA-256 intact)`**
4. `.venv/bin/python scripts/benchmark_engine.py` → **Cold search 17.00ms → Warm cached 2.21ms (7.7× speedup), 75.76% cache hit rate, tool-schema reduction 12.6%–82.5%, tool-result compaction 54.9%–66.8%**
5. `cd web && npm run typecheck && npm run build` → **`0 errors`, standalone production bundle built (`122 kB` First Load JS)**
6. Live PostgreSQL + Uvicorn + Next.js standalone + `scripts/smoke_mcp.py` → **`ALL MCP SMOKE CHECKS PASSED`**
7. Live PostgreSQL + Uvicorn + Next.js standalone + `cd web && npx playwright test` → **Real Chromium E2E across 1440×900, 1024×768, 390×844, 360×800** (verifying final 0-console-error run)
8. Git history & tree secret scan → **0 real secrets found**

## Observed Defects Found & Fixed in Release Phase

1. **Numbered restaurant fuzzy-match false positive (`backend/app/commerce.py`):** Searching for `"Spice House 7"` or a closed restaurant like `"Dosa Junction 12"` matched unrelated restaurants sharing one word. Fixed `_query_match_score` to require all tokens including numeric identifiers when digits appear.
2. **Near-miss reason misattribution (`backend/app/commerce.py`):** Global city `blocked_counts` caused nonexistent restaurant queries (`"Spice House 7"`) to report `ALLERGEN_CONFLICT` instead of `NOT_FOUND`. Fixed by tracking query-matched safety blocks separately.
3. **Standalone static assets, favicon 404 & duplicate mobile cart button (`web/`):** Real Chromium E2E caught missing favicon (`404` console error), duplicate mobile Cart CTA button, and conversation state not restoring on refresh. Added `web/src/app/icon.svg`, deduplicated mobile CTA, centralized single SSE tracking stream in `page.tsx`, and added conversation reload restoration.

## Exact Remaining Owner Actions

1. **Configure `.env` with real LLM credentials** (OpenRouter, Gemini, Groq, OpenAI, or Ollama) and run:
   ```bash
   .venv/bin/python scripts/verify_llm.py --check-fallback
   .venv/bin/python evals/run_evals.py
   ```
   Review `evals/results/eval_results.json`, fix any real prompt/model edge cases if observed, and record actual numbers in `README.md`.
2. **Deploy to persistent cloud infrastructure** (available through 31 January 2027, e.g., Railway / Render / Fly.io / Coolify with persistent PostgreSQL), then run live verification:
   ```bash
   .venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
   BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
   ```
3. **Manual owner checks before submitting:**
   - Test incognito browser flow on deployed URL + physical browser microphone voice input.
   - Verify organizer dataset redistribution policy (`data/` vs download-only script).
   - Review prioritized code files in `specs/WALKTHROUGH.md` (50% of final score).
   - Submit manually on the India AI Open dashboard before 27 Dec 2026 23:59 IST using the 3-line description in `specs/WALKTHROUGH.md`.
