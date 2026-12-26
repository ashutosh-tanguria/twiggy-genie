# Build Status — Twiggy Genie V3.0.1 Gold Release

Updated: 27 Dec 2026 (01:50 IST). **Twiggy Genie V3.0.1 is deployed publicly on Vercel + Render, verified end-to-end across live HTTPS health/readiness, public demo auth/recommendations/cart/checkout/tracking, live remote Streamable HTTP MCP smoke & programmatic MCP Apps checks (`https://twiggy-genie-jh1y.onrender.com/mcp`), owner manual verification in external MCP Inspector v2.21.0 (Bearer auth, MCP initialization, app discovery, tool execution, and external HTML rendering of all 4 tool-linked Apps displaying raw structured results), `56/56` PostgreSQL security/regression tests, `100/100` deterministic stress scenarios, `12/12` independent real-LLM scenarios, `40/40` official real-LLM evals (`0%` safety violations, `0` unauthorized/duplicate orders), `50-VU` local load testing (`765` requests, `85/85` atomic orders, `0` errors, `0` duplicates), `0` npm vulnerabilities, and green GitHub Actions CI. Ready for participant final review and manual competition submission (with Render free-tier cold-start/retention, raw structured results inside rendered MCP App HTML, and untested Claude Desktop / Cursor host compatibility honestly disclosed).**

## Live Deployed Endpoints

- **Frontend (Vercel):** https://twiggy-genie-ten-nu.vercel.app/
- **Backend API (Render):** https://twiggy-genie-jh1y.onrender.com
- **Remote MCP Endpoint:** https://twiggy-genie-jh1y.onrender.com/mcp

| Gate / Area | Status | Actual Evidence / Limitation |
|---|---|---|
| Public Persistent Cloud Deployment (Vercel + Render) | **PASSED (FREE-TIER CAVEAT)** | Frontend (`HTTP/2 200`), Backend `/health` & `/readyz` (`200 OK`, `3.0.1`, `db: connected`, `120` restaurants / `3,000` dishes). Render free-tier web service sleeps after ~15m idle (~30–60s cold start); owner must monitor service & managed DB availability through 31 Jan 2027. |
| Live Remote Streamable HTTP MCP Smoke (`scripts/smoke_mcp.py`) | **PASSED (LIVE HTTPS)** | Verified on `https://twiggy-genie-jh1y.onrender.com/mcp`: unauth `401`, `/api/eval/token`, 10 tools, 5 MCP Apps resources, `get_menu(R001)` description-stripped, `add_to_cart`, `preview_order`, forged confirmation rejected (`CONFIRMATION_INVALID`), `place_order`, idempotent replay, `cancel_order`. |
| Live Remote MCP Apps & Scoped Auth (`scripts/verify_mcp_apps.py`) | **PASSED (6/6 PROGRAMMATIC)** | `evals/results/mcp_apps_verification_v3.json` against `https://twiggy-genie-jh1y.onrender.com/mcp`: resource discovery, retrieval, empty CSP + zero secrets, tool-to-UI links, structured JSON fallback, scoped token `INSUFFICIENT_SCOPE`. |
| External MCP Inspector v2.21.0 Verification (Owner Manual) | **PASSED (INSPECTOR ONLY)** | Manually verified by owner on `https://twiggy-genie-jh1y.onrender.com/mcp`: Bearer auth, MCP initialization, app discovery, tool execution, and external HTML rendering succeeded for all 4 tool-linked Apps (`search_restaurants`, `view_cart`, `preview_order`, `track_order`). UI currently displays raw structured results inside rendered HTML. **Untested:** Claude Desktop & Cursor compatibility not verified. |
| Live Web Demo Flow (Vercel → Render) | **PASSED** | Public demo authentication, AI recommendations, cart, checkout, and order tracking working live on `https://twiggy-genie-ten-nu.vercel.app/`. |
| Portable `requirements.lock` & Fresh Py3.12 Install | **PASSED** | `uv pip compile` (0 local/editable paths); installed cleanly with `pip` in fresh Python 3.12 venv + `pip install --no-deps -e .` (`CLEAN_PIP_VENV_OK`) |
| GitHub Actions CI (`.github/workflows/ci.yml`) | **PASSED (GREEN)** | Both `backend-and-deterministic-evals` & `frontend-build` green on `main` (re-verified on final release commit) |
| Dataset Integrity (SHA-256) | **PASSED** | All 6 files in `data/` SHA-256 intact (`scripts/download_dataset.py`); 120 restaurants / 3,000 dishes unmodified |
| Fresh PG Migration Chain (`0001` → `0004`) + Backup/Restore | **PASSED** | Verified step-by-step on isolated PG 16 + double idempotent seed + `VERIFY_RESTORE=1 ./scripts/backup_restore.sh` |
| Backend Lint & PostgreSQL Test Suite | **PASSED (56/56)** | `.venv/bin/ruff check` = 0 errors; `.venv/bin/pytest -v backend/tests` = **56 passed, 0 failed** (includes new `test_d15` ranking & grounding test) |
| Independent 100-Scenario Deterministic Stress | **PASSED (100/100)** | `evals/results/stress_deterministic_100.json` — 100/100 on real PostgreSQL |
| Independent 12-Scenario Real-LLM Suite | **PASSED (12/12)** | `evals/results/stress_independent_llm.json` — 12/12, avg `10.64s`, 0 violations, 0 unauthorized |
| Official 40-Intent Real-LLM Eval (`nvidia/nemotron-3.5-lightning`) | **PASSED (40/40)** | `evals/results/eval_results.json`: **40/40 (100.0%)**, 0 violations, 0 unauthorized, 0 duplicates, 0 provider errors, mean **6,084.7ms**, P95 **13,019.8ms**, cache **54.40%**. |
| Reproducible Local Load Test (10 / 25 / 50 VUs) | **PASSED (LOCAL)** | `evals/results/load_test_v3.json`: **765/765 reqs**, **85/85 atomic orders** across 255 simultaneous confirmation races, **0 errors**, **0 duplicates**, **0 violations** |
| Frontend Typecheck, Build, npm Audit & Final Polish | **PASSED** | `npm audit` = **0 vulnerabilities**; `tsc --noEmit` + `next build` = 0 errors; V3.0.1 labels & XSS-safe GFM Markdown tables verified |
| Secret Hygiene & Hardcoded Path Audit | **PASSED** | 0 real credentials in workspace or Git history; 0 hardcoded `/home/` paths in application/CI/lockfile code |

## V3.0.1 Audit & Final Release Issue Register

| ID | Severity | Area | Root Cause | Fix & Regression Test | Status |
|---|---|---|---|---|---|
| D01 | **P0** | CI / Lockfile / Docker | `requirements.lock` line 81 had `-e file:///home/...`; `opentelemetry-api` undeclared in `pyproject.toml` | Regenerated portable `requirements.lock`, added `[build-system]` + `opentelemetry-api`, hardened Docker/CI + `test_d01` | **FIXED** |
| D02 | **P0** | Operational Auth | `/api/ops/metrics` allowed any authenticated user or evaluator token | Added `OPS_API_KEY` + `require_ops_access` (`401`/`403`/`200`) + `test_d02` | **FIXED** |
| D03 | **P0** | MCP Scope Isolation | Personal scoped MCP tokens (`typ=mcp_personal`) accepted by REST endpoints | Rejected `mcp_personal` tokens on REST & SSE (`403 MCP_TOKEN_REST_FORBIDDEN`) + `test_d03_d05` | **FIXED** |
| D04 | **P0** | ConfirmLock >₹2,000 | Duplicate Step 1 clicks could bypass Step 2; lacked row lock & group `Idempotency-Key` | Enforced `with_for_update()` + explicit `confirm_high_value_step=True` + `Idempotency-Key` + `test_d04` | **FIXED** |
| D05 | **P1** | Scope Validation | `normalize_mcp_scopes` silently granted default scopes on invalid input | Strict `422` validation on `MintMcpTokenRequest.scopes` & `normalize_mcp_scopes` + `test_d03_d05` | **FIXED** |
| D06 | **P1** | DB Pool / Concurrency | SSE held DB session up to 7.5 min; 50-VU load test hit QueuePool deadlock; locked error paths lacked rollback | Per-tick SSE sessions, immediate read-only `db.commit()` in auth, `pool_size=20/max_overflow=30`, `db.rollback()` on locked errors (50-VU: `0` errors) | **FIXED** |
| D07 | **P1** | Food Passport | Invalid `shared_diet` caused HTTP 500; import lacked size limit & nested secret scan | Structured `INVALID_SCHEMA`, 16 KB cap, recursive forbidden-key scan + `test_d07` | **FIXED** |
| D08 | **P1** | Observability | Agent/provider/tool metrics not wired; generic error frame unredacted | Wired metrics in `agent.py` & `agent_graph.py`, applied `sanitize_error_text()` + `test_d08` | **FIXED** |
| D09 | **P2** | Trust / Optimizer | `_safe_dish_summary` used `profile.allergens`; `optimizer.py` hardcoded `2000` | Passed `policy.excluded_allergens` & `get_settings().high_value_threshold_inr` | **FIXED** |
| D10 | **P2** | CORS / Versioning | Production CORS appended `localhost:3000`; version strings at `3.0.0` | Restricted auto-localhost CORS to dev origins; aligned version to `3.0.1` | **FIXED** |
| D11 | **P2** | Judge UX & A11y | No one-click isolated demo login; missing modal ARIA semantics | Added **Try Genie Instantly** isolated demo + 5-step guide + modal ARIA semantics | **FIXED** |
| D12 | **P2** | npm Supply Chain | 2 transitive `postcss <=8.5.22` advisories inside Next 15.5.31 | Added `"overrides": { "postcss": "$postcss" }` (`^8.5.35`) → `0` vulnerabilities | **FIXED** |
| D13 | **P2** | Portability & Prompt | Hardcoded `/home/` in `playwright.config.ts`; unnecessary venue question on Intent #22 | Replaced with `os.homedir()` / env var; added catalogue-search grounding rule | **FIXED** |
| D14 | **P2** | Near-Miss & What-If | Dual dish+budget miss (Intent #34) returned empty alternatives & What-If options | Strictly safe lowest-cost open-city fallback + `BUDGET_AND_CUISINE_RELAX` / `ETA_AND_CUISINE_RELAX` + `test_d14` (40/40 evals) | **FIXED** |
| D15 | **P2** | Frontend Polish, Ranking & Grounding | Outdated V2.0 labels in `layout.tsx`/`page.tsx`; `RichText.tsx` lacked Markdown table rendering; MCP `search_restaurants` lacked `sort_by`; `get_menu` omitted dish `rating` for LLM; LLM could claim unsupported included sides/ingredients | Updated labels to `V3.0.1`; added XSS-safe GFM Markdown table renderer; exposed `sort_by` & fixed match-tier/dish-rating sorting; added `rating` to `get_menu` compact output; strengthened prompt + deterministic `verify_grounded_response` unsupported-side guard + `test_d15` | **FIXED** |

## Remaining Owner Actions Before Manual Submission

1. **Review final diff & prioritized walkthrough files (`specs/WALKTHROUGH.md`)** before submitting on the competition dashboard.
2. **Monitor Render free-tier & managed PostgreSQL availability through 31 January 2027:** Render free-tier web services spin down after ~15 min idle (~30–60s wakeup); ensure backend and database remain active through the judging window.
3. **Optional manual checks:** Physical device microphone voice check on `https://twiggy-genie-ten-nu.vercel.app/` and (if desired) external **Claude Desktop** / **Cursor** MCP host testing (external **MCP Inspector v2.21.0** verification on `https://twiggy-genie-jh1y.onrender.com/mcp` is already complete).
4. **Submit manually on the competition dashboard** (verify official deadline & paste <=600-character 3-line description; links lock on submission).
