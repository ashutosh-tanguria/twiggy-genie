# Changelog — Twiggy Genie

## V3.0.1 — Gold Release Hardening (27 Dec 2026)

### CI, Packaging & Supply-Chain Security
- **Portable Lockfile & Docker Build (`requirements.lock`, `pyproject.toml`, `Dockerfile.backend`, `.github/workflows/ci.yml`):** Removed non-portable local `-e file:///home/...` path from `requirements.lock`, declared explicit `opentelemetry-api` and `[build-system]` in `pyproject.toml`, regenerated `requirements.lock` via `uv pip compile`, added CI portability guard + `pip install --no-deps -e .` + Node 22 alignment; verified in a fresh Python 3.12 virtualenv.
- **Zero npm Vulnerabilities (`web/package.json`, `web/package-lock.json`):** Patched transitive `postcss <=8.5.22` advisories (`GHSA-qx2v-qp2m-jg93`, `GHSA-6g55-p6wh-862q`, `GHSA-fxqj-rqcc-2cmp`, `GHSA-r28c-9q8g-f849`) cleanly via npm `overrides` (`postcss@^8.5.35`) with 0 breaking changes.
- **Portability (`web/playwright.config.ts`):** Removed hardcoded local username path in favor of `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` / `os.homedir()`.

### Security, Authorization & Concurrency Hardening
- **Operational Authorization (`backend/app/auth.py`, `backend/app/api.py`, `backend/app/config.py`):** Restricted `/api/ops/metrics` to dedicated operational credentials (`X-Ops-Key` matching `OPS_API_KEY` or `role="ops"` token); regular authenticated users now receive `403 OPS_ACCESS_DENIED`.
- **Scoped MCP Token Isolation & Validation (`backend/app/auth.py`, `backend/app/schemas.py`):** Blocked `typ="mcp_personal"` tokens from accessing REST & SSE endpoints (`403 MCP_TOKEN_REST_FORBIDDEN`) and rejected invalid/empty scope lists with HTTP `422`.
- **ConfirmLock >₹2,000 Double-Click Protection (`backend/app/agent.py`, `backend/app/groups.py`, `web/src/components/GroupDiningModal.tsx`, `web/src/lib/api.ts`):** Enforced explicit `confirm_high_value_step=True`, `FOR UPDATE` confirmation locking, `IntegrityError` race recovery, and `Idempotency-Key` on group checkout so duplicate Step 1 clicks never bypass Step 2.
- **50-VU Concurrency & SSE Pool Fixes (`backend/app/auth.py`, `backend/app/db.py`, `backend/app/api.py`, `backend/app/agent.py`, `backend/app/groups.py`):** Resolved a real FastAPI/SQLAlchemy QueuePool threadpool-starvation deadlock under 50 VUs (150 concurrent placement races) by releasing read-only auth connections immediately (`db.commit()` with `expire_on_commit=False`) and sizing PG pool `20/30`; refactored `/api/orders/{id}/stream` to use short-lived per-tick sessions; added `db.rollback()` on locked error returns.
- **Food Passport, Near-Miss/What-If & Observability Hardening (`backend/app/food_passport.py`, `backend/app/commerce.py`, `backend/app/what_if.py`, `backend/app/agent.py`, `backend/app/agent_graph.py`, `backend/app/main.py`):** Added 16 KB import cap, recursive sensitive-field scan, clean error handling on invalid `shared_diet`, multi-constraint safe near-miss & `BUDGET_AND_CUISINE_RELAX` / `ETA_AND_CUISINE_RELAX` What-If fallback (restoring 40/40 live evals without hardcoding answers or relaxing hard safety), live agent/provider/tool telemetry recording, SSE error redaction, and production CORS origin restriction.

### Judge Experience & Regression Coverage
- **Guided "Try Genie" First Experience (`web/src/components/AuthScreen.tsx`, `web/src/components/ChatWorkspace.tsx`):** Added one-click isolated demo login (disposable account via `/api/eval/token`, zero shared credentials or judge LLM key required) and a collapsible 5-step walkthrough guide.
- **Regression Suite (`backend/tests/test_v3_0_1_gold_release_hardening.py`):** Added 7 new security, ConfirmLock, Food Passport, multi-constraint What-If/near-miss, and independent Pareto-dominance reference tests (`55/55` PostgreSQL tests passing; `40/40` official live LLM evals passing).

## V3.0 — Production Edition (26 Dec 2026)

### Intelligence, Trust & Safety Upgrades
- **Genie Food Passport (`backend/app/food_passport.py`, `web/src/components/FoodPassportSection.tsx`):** Portable, versioned 4-layer food preference model separating hard safety restrictions, DB-persisted session constraints, learned soft preferences, and contextual IST recommendations; versioned snapshots (`food_passport_snapshots`), conflict detection, PII-free & credential-free JSON export, non-weakening JSON import (never silently drops allergies or weakens permanent diet), and preview invalidation on budget/safety changes.
- **Genie Negotiator (`backend/app/optimizer.py`):** Deterministic Pareto-frontier multi-objective meal optimization selecting up to 3 genuinely distinct non-dominated recommendations (*Best Value*, *Fastest Delivery*, *Best Rated / Balanced Choice*) with strictly catalogue-verified price, ETA, and rating trade-offs.
- **Advanced What-If Intelligence (`backend/app/what_if.py`):** Plain-English blocking summaries, smallest practical adjustment guidance, and collapsible technical details while strictly preserving immutable diet, allergen, city, open-restaurant, and authorization rules.
- **Genie Autopilot (`backend/app/autopilot.py`):** Saved recurring meal plans (`saved_meal_plans`) with natural-language schedule/budget parsing and on-demand safe suggestions; strictly never places orders automatically; honestly discloses absence of background push scheduler in simulation mode.
- **Genie Rescue (`backend/app/recovery.py`):** Unified execution-reconciliation state machine (`DETECTED -> RECONCILED -> RECOVERABLE | BLOCKED -> USER_REVIEW -> COMPLETED`) reconciling authoritative PostgreSQL cart, restaurant availability, live price/snapshot drift, expired confirmations, and group versions, generating safe replacements via the optimizer and requiring renewed user authorization.
- **Genie Trust (`backend/app/trust.py`):** Ingredient & allergen provenance classification (`catalogue_declared`, `merchant_verified`, `unknown`, `conflicting`) without altering dataset records; fail-safe rejection of missing/unknown/conflicting allergen metadata; integrated across food cards, cart views, meal plans, and Order Decision Receipts.
- **Genie Secure Connect (`backend/app/auth.py`, `backend/app/mcp_server.py`):** Least-privilege scoped MCP credentials (`catalogue:read`, `cart:read`, `cart:write`, `orders:preview`, `orders:place`, `orders:track`, `orders:cancel`) persisted as metadata-only audit records (`mcp_access_tokens`), `INSUFFICIENT_SCOPE` enforcement on `/mcp`, `jti`-based revocation, and 100% backward compatibility for `POST /api/eval/token`.
- **Group Dining Hardening (`backend/app/groups.py`):** Row-level `FOR UPDATE` locking on group joins and confirmation approval, idempotent replay on duplicate checkout, live member/shared policy + availability revalidation at approval time, host-only participant removal (`DELETE /api/groups/{id}/members/{member}`), and host budget update with automatic preview invalidation.
- **Multilingual Hindi (Devanagari) & Accessibility:** Added Devanagari Hindi allergy/diet extraction and strict Yes/No gate phrases; WCAG 2.2 AA modal semantics (`role="dialog"`, `aria-modal`, Escape-key close), `prefers-reduced-motion`, and Genie Rescue reconnect banner.

### Production Infrastructure, CI/CD & Verification
- **Alembic Migration `0004_v3_0_production`:** Additive schema for Food Passport, Autopilot, Scoped MCP Tokens, and Rescue Events.
- **Commercial Provider Abstraction (`backend/app/providers.py`):** Clean `CommerceProvider` Protocol with `SeededSimulationProvider` and strict `SIMULATION`-only evaluator isolation.
- **Observability & Probes (`backend/app/observability.py`, `backend/app/main.py`):** OpenTelemetry tracing hooks, redacted structured JSON logs, `/healthz`, `/readyz`, and authenticated `/api/ops/metrics`.
- **CI/CD, Backup/Restore, Load Testing & MCP Apps Verification:** Added `.github/workflows/ci.yml`, `scripts/backup_restore.sh` (caught & fixed PG17→PG16 `transaction_timeout` restore issue), `scripts/load_test.py` (up to 50 VUs / 450 requests / 50/50 atomic orders / 0 duplicates), and `scripts/verify_mcp_apps.py` (6/6 programmatic MCP Apps & scope checks).

## V2.0 — Agentic Commerce Intelligence (26 Dec 2026 · Tag `v2.0-baseline`)
- Added Genie Optimizer & Smart Combo Builder, Genie What-If Engine, Genie Express 0-LLM fast paths, Order Decision Receipts, PostgreSQL `Idempotency-Key`, failed-modification preview invalidation fix, Genie Compass, Genie Memory pause/clear, 5 MCP Apps UI resources, Genie Connect, Group Dining bonus, Genie Shield 8/8, Voice Concierge, PWA shell, and 100-scenario + 12-LLM independent stress suite.
- Verified at `40/40` official live intents (7.96s mean / 15.71s P95), `100/100` stress, `12/12` independent LLM, `39/39` Postgres tests.

## V1.1 — Provider-Independent Hardening (26 Dec 2026 · Tag `v1.1-baseline`)
- Added 6-provider LLM layer + circuit breaker + fallback, LangGraph routing, policy-fingerprinted read-only cache, preference memory, RichText formatting, Dish Comparison cards, and 30 PostgreSQL security tests (`40/40` live intents at 11.37s mean).

## V1.0 — Mandatory Competition Foundation (26 Dec 2026)
- FastAPI + PostgreSQL 16 + official FastMCP `/mcp` (10 tools) + `POST /api/eval/token` + SafeCart + ConfirmLock + Yes Gate + Next.js 15 workspace over unmodified 120-restaurant / 3,000-dish dataset.
