# Build Status — Twiggy Genie V3.0.1 Gold Release

Updated: 27 Dec 2026 (00:46 IST). **Twiggy Genie V3.0.1 is audited, security-hardened, finalized, and verified locally across clean Python 3.12 installation, PostgreSQL 16 migrations + isolated backup/restore, `55/55` PostgreSQL security/regression tests, `100/100` deterministic stress scenarios, `12/12` independent real-LLM scenarios, `40/40` official real-LLM evals (`0%` safety violations, `0` unauthorized/duplicate orders, `6.08s` mean / `13.02s` P95, `54.4%` cache), `50-VU` load testing (`765` requests, `85/85` atomic orders, `0` errors, `0` duplicates), `0` npm security vulnerabilities, `6/6` programmatic MCP Apps checks, Chromium Playwright E2E (`0` console errors), and green GitHub Actions CI. Final release tag (`v3.0.1`) and verdict remain BLOCKED strictly on external persistent cloud deployment & live public-URL verification (no hosting credentials configured in workspace).**

| Gate / Area | Status | Actual Evidence / Blocker |
|---|---|---|
| Portable `requirements.lock` & Fresh Py3.12 Install | **PASSED** | `uv pip compile` (0 local/editable paths); installed cleanly with `pip` in fresh Python 3.12 venv + `pip install --no-deps -e .` (`CLEAN_PIP_VENV_OK`) |
| GitHub Actions CI (`.github/workflows/ci.yml`) | **PASSED (GREEN)** | Both `backend-and-deterministic-evals` & `frontend-build` green on GitHub Actions (`main`); re-verified on final commit |
| Dataset Integrity (SHA-256) | **PASSED** | All 6 files in `data/` SHA-256 intact (`scripts/download_dataset.py`); 120 restaurants / 3,000 dishes unmodified |
| Fresh PG Migration Chain (`0001` → `0004`) + Idempotent Seed | **PASSED** | Verified step-by-step on isolated temporary PostgreSQL 16 instance + double idempotent seed (`0` duplicate inserts) |
| PostgreSQL Backup & Isolated Restore | **PASSED** | `VERIFY_RESTORE=1 ./scripts/backup_restore.sh` restored `120` restaurants, `3,000` dishes, `0004_v3_0_production` cleanly into isolated schema |
| Backend Lint & PostgreSQL Test Suite | **PASSED (55/55)** | `.venv/bin/ruff check` = 0 errors; `.venv/bin/pytest -v backend/tests` = **55 passed, 0 failed in 10.26s** |
| Independent 100-Scenario Deterministic Stress | **PASSED (100/100)** | `evals/results/stress_deterministic_100.json` — 100/100 in 3.54s on real PostgreSQL |
| Independent 12-Scenario Real-LLM Suite | **PASSED (12/12)** | `evals/results/stress_independent_llm.json` — 12/12, avg `10.64s`, 0 violations, 0 unauthorized |
| Official 40-Intent Real-LLM Eval (`nvidia/nemotron-3.5-lightning`) | **PASSED (40/40)** | `evals/results/eval_results.json`: **40/40 (100.0%)**, 0 violations, 0 unauthorized, 0 duplicates, 0 provider errors, mean **6,084.7ms**, P95 **13,019.8ms**, cache **54.40%**. Fixed genuine multi-constraint near-miss/What-If blind spot (D14) without hardcoding answers or altering assertions. |
| Reproducible Load Test (10 / 25 / 50 VUs) | **PASSED** | `evals/results/load_test_v3.json`: **765/765 reqs**, **85/85 atomic orders** across 255 simultaneous confirmation races, **0 errors**, **0 duplicates**, **0 violations** |
| MCP Smoke & MCP Apps Programmatic Verification | **PASSED (Local SDK)** | `scripts/smoke_mcp.py` (`ALL MCP SMOKE CHECKS PASSED`) + `scripts/verify_mcp_apps.py` (`6/6` programmatic checks passed; desktop GUI host requires manual post-deploy check) |
| Frontend Typecheck, Build, npm Audit & Playwright E2E | **PASSED** | `npm audit` = **0 vulnerabilities**; `tsc --noEmit` + `next build` = 0 errors (`140 kB` First Load JS); Chromium Playwright E2E passed (`26.6s`, 0 console errors) |
| Secret Hygiene & Hardcoded Path Audit | **PASSED** | 0 real credentials in workspace or Git history; 0 hardcoded `/home/` paths in application/CI/lockfile code |
| **Public Persistent Cloud Deployment (through 31 Jan 2027)** | **BLOCKED (HOSTING CREDS)** | No cloud hosting CLI/credentials configured in workspace. `render.yaml`, `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml` ready. |
| **Live Public HTTPS + External Desktop MCP + Mic/PWA Verification** | **BLOCKED (DEPENDS ON DEPLOY)** | Must run against public HTTPS URLs after owner deploys. |

## V3.0.1 Independent Audit Issue Register

| ID | Severity | Area | Root Cause | Fix & Regression Test | Status |
|---|---|---|---|---|---|
| D01 | **P0** | CI / Lockfile / Docker | `requirements.lock` line 81 had `-e file:///home/...`; `Dockerfile.backend` grep missed `-e`; `opentelemetry-api` undeclared in `pyproject.toml` | Regenerated portable `requirements.lock` via `uv pip compile`, added `[build-system]` + `opentelemetry-api`, hardened `Dockerfile.backend` & CI + `test_d01` | **FIXED** |
| D02 | **P0** | Operational Auth | `/api/ops/metrics` allowed any authenticated user or evaluator token | Added `OPS_API_KEY` + `require_ops_access` (`401` unauth, `403` regular user, `200` valid ops key) + `test_d02` | **FIXED** |
| D03 | **P0** | MCP Scope Isolation | Personal scoped MCP tokens (`typ=mcp_personal`) were accepted by REST `get_current_user_and_payload` without scope checks | Rejected `mcp_personal` tokens on REST & SSE endpoints (`403 MCP_TOKEN_REST_FORBIDDEN`) + `test_d03_d05` | **FIXED** |
| D04 | **P0** | ConfirmLock >₹2,000 | `approve_confirmation_action` & `approve_group_order_service` ignored `confirm_high_value_step`, allowing duplicate Step 1 clicks to bypass Step 2; lacked row lock & group `Idempotency-Key`/`IntegrityError` recovery | Enforced `with_for_update()` + explicit `confirm_high_value_step=True` + `Idempotency-Key` + `IntegrityError` handling in backend & `GroupDiningModal.tsx` + `test_d04` | **FIXED** |
| D05 | **P1** | Scope Validation | `normalize_mcp_scopes` silently granted 6 default scopes when invalid scopes were passed | Strict 422 validation on `MintMcpTokenRequest.scopes` & `normalize_mcp_scopes` + `test_d03_d05` | **FIXED** |
| D06 | **P1** | DB Pool / Concurrency | (a) SSE `/api/orders/{id}/stream` held a single DB session up to 7.5 min; (b) 50-VU load test hit a real FastAPI/SQLAlchemy QueuePool threadpool-starvation deadlock (`30` conns < `40` AnyIO threads across sync auth + route steps); (c) `FOR UPDATE` early rejections left locks open | (a) Short-lived per-tick sessions + SSE metrics; (b) immediate read-only `db.commit()` in `get_current_user_and_payload` + `pool_size=20/max_overflow=30`; (c) `db.rollback()` on locked error returns. Verified 50-VU load test: `0` errors. | **FIXED** |
| D07 | **P1** | Food Passport | Invalid `household_preferences.shared_diet` caused HTTP 500; import lacked size limit & nested secret scan | Structured `INVALID_SCHEMA`, 16 KB JSON size limit, recursive forbidden-key scan + `test_d07` | **FIXED** |
| D08 | **P1** | Observability | `metrics.record_agent_turn`, `provider_failures_total`, `tool_failures_total` were never called; generic error frame unredacted | Wired metrics in `agent.py` & `agent_graph.py`, applied `sanitize_error_text()` + `test_d08` | **FIXED** |
| D09 | **P2** | Trust / Cache / Optimizer | `_safe_dish_summary` used `profile.allergens` instead of `policy.excluded_allergens`; `optimizer.py` hardcoded `2000` | Passed `policy.excluded_allergens` & used `get_settings().high_value_threshold_inr` | **FIXED** |
| D10 | **P2** | CORS / Versioning | Production CORS always appended `localhost:3000`; version strings at `3.0.0` | Restrict auto-localhost CORS to non-HTTPS dev origins; aligned version to `3.0.1` | **FIXED** |
| D11 | **P2** | Judge UX & A11y | No one-click isolated demo login on `AuthScreen`; missing `role="dialog"` on `GroupDiningModal` | Added **Try Genie Instantly** isolated demo + 5-step guide + modal ARIA semantics | **FIXED** |
| D12 | **P2** | npm Supply Chain | 2 transitive `postcss <=8.5.22` advisories inside Next 15.5.31 | Added `"overrides": { "postcss": "$postcss" }` (`^8.5.35`) → `npm audit` reports **0 vulnerabilities** | **FIXED** |
| D13 | **P2** | Portability & Agent Prompt | Hardcoded `/home/ashutosh-tanguria/...` in `web/playwright.config.ts`; LLM asked unnecessary venue question on Intent #22 | Replaced with `os.homedir()` / env var; added general catalogue-search grounding rule in `agent.py` | **FIXED** |
| D14 | **P2** | Near-Miss & What-If Engine | When BOTH dish/cuisine AND budget/ETA missed simultaneously (e.g., Intent #34 in Hyderabad: 0 desserts and 0 safe dishes ≤ ₹150), `search_restaurants_service` and `compute_what_if_alternatives` returned empty `alternatives` & `what_if_options` | Added strictly safety-compliant lowest-cost open-city fallback (`near_miss_closest_safe`) & user-authorized `BUDGET_AND_CUISINE_RELAX` / `ETA_AND_CUISINE_RELAX` What-If option while keeping `count=0` and hard budget/diet/allergen blocks intact + `test_d14` (40/40 live evals) | **FIXED** |

## Exact Minimal Owner Actions to Unblock Final Release

1. **Confirm secret rotation & local `.env` model:** Confirm any previously exposed keys from earlier sessions were rotated, and update local `.env` `LLM_MODEL=nvidia/nemotron-3.5-lightning` (replacing retired `google/gemini-2.5-flash`) plus optional `OPS_API_KEY`.
2. **Deploy persistent cloud hosting (must stay live through 31 January 2027):**
   - Connect `https://github.com/ashutosh-tanguria/twiggy-genie` to Render via `render.yaml` (or Railway/Fly.io using `Dockerfile.backend` & `Dockerfile.web` + persistent PostgreSQL 16).
   - Set `LLM_API_KEY`, `WEB_ORIGIN=https://<web-host>`, `MCP_BASE_URL=https://<api-host>/mcp`, `NEXT_PUBLIC_API_BASE_URL=https://<api-host>`.
3. **Run live public verification against deployed HTTPS URLs:**
   ```bash
   .venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
   .venv/bin/python scripts/verify_mcp_apps.py --base-url https://<PUBLIC_BACKEND_URL>
   cd web && BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
   ```
4. **Manual owner checks before tagging `v3.0.1` & submitting:**
   - Complete an incognito browser checkout + refresh persistence + physical microphone voice test + PWA install check on the live HTTPS URL.
   - Connect an external desktop MCP host (MCP Inspector UI / Claude Desktop / Cursor) to `https://<PUBLIC_BACKEND_URL>/mcp`.
   - Confirm competition deadline discrepancy (dashboard vs public rules page) & dataset redistribution permission if required.
   - Review prioritized source files in `specs/WALKTHROUGH.md`, tag `v3.0.1` once live checks pass, and submit manually on the competition dashboard.
