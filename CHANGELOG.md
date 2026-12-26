# Changelog — Twiggy Genie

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
