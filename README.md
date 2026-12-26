# Twiggy Genie V3.0 — Production Edition

**India AI Open · Round 2 · AI Engineer (Build)**

> **Governing Principle:** *Advanced intelligence underneath. Effortless simplicity on the surface.*  
> **Safety Law:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie V3.0 is a production-hardened agentic food-commerce platform and authenticated remote Streamable HTTP MCP server built over the unmodified competition dataset (**120 restaurants, 3,000 dishes across 6 Indian cities, exact original IDs**):

1. **Deterministic PostgreSQL Commerce, SafeCart, ConfirmLock & V3.0 Intelligence Engine:**
   - **Genie Food Passport:** Portable, versioned 4-layer preference identity (hard safety, DB-persisted session constraints, learned soft preferences, contextual IST suggestions) with conflict detection, PII/credential-free JSON export, and non-weakening JSON import.
   - **Genie Negotiator:** Deterministic **Pareto-frontier** multi-objective meal optimizer selecting up to 3 genuinely distinct non-dominated recommendations (*Best Value*, *Fastest Delivery*, *Best Rated / Balanced Choice*) with strictly catalogue-verified trade-offs.
   - **Advanced What-If Intelligence:** Plain-English blocking summaries, smallest practical adjustments, and collapsible technical details while strictly preserving immutable dietary, allergen, city, open-restaurant, and authorization boundaries.
   - **Genie Rescue:** Unified execution-reconciliation state machine (`DETECTED -> RECONCILED -> RECOVERABLE | BLOCKED -> USER_REVIEW -> COMPLETED`) backed by PostgreSQL `Idempotency-Key` records and safe optimizer replacements.
   - **Genie Trust:** Explicit ingredient/allergen provenance (`catalogue_declared`, `merchant_verified`, `unknown`, `conflicting`) with fail-safe blocking of unknown/conflicting metadata, integrated across cards, cart reviews, and Order Decision Receipts.
   - **Genie Autopilot:** Saved recurring meal plans & on-demand safe proposals that **never** automatically place orders.
   - **Hardened Group Dining (Official Bonus):** Single-restaurant shared cart with privacy-preserving shared restrictions, `FOR UPDATE` transactional locking, idempotent checkout, host-only participant removal/budget updates, and version-bound ConfirmLock checkout.
2. **Authenticated Remote Streamable HTTP MCP Server (`/mcp`), Scoped Credentials & MCP Apps:**
   - Exact `/mcp` Streamable HTTP endpoint (`ExactPathASGIRoute`), exact `POST /api/eval/token` evaluator contract, and all **10 approved tools** preserved with backward-compatible schemas.
   - **Genie Secure Connect:** Least-privilege scoped personal MCP tokens (`catalogue:read`, `cart:read`, `cart:write`, `orders:preview`, `orders:place`, `orders:track`, `orders:cancel`), metadata-only audit trail (zero stored raw tokens), and immediate `jti` revocation.
   - **5 Sandboxed MCP Apps UI Resources:** `ui://twiggy-genie/*` (`text/html;profile=mcp-app`, empty CSP, zero credentials, verified programmatically via official Python MCP SDK alongside structured JSON fallback).
3. **Market-Grade Next.js 15 PWA Consumer Workspace:**
   - Progressive disclosure keeping the default surface simple (Chat, Cart, Profile, Orders), warm ivory/orange/charcoal palette, XSS-safe `<RichText>`, Pareto MealPlan & What-If cards, Food Passport & Autopilot inside Profile, Genie Shield 8/8, EN/HI Voice Concierge, WCAG 2.2 AA modal/keyboard/reduced-motion support, and safe shell-only PWA (`sw.js`) with Genie Rescue reconnect reconciliation.

- **Public Repository:** https://github.com/ashutosh-tanguria/twiggy-genie
- **Recoverable Git Checkpoints:** `v1.1-baseline` (`6711d34`), `v2.0-baseline` (`7ab40a8`)
- **Live Deployed URL:** *Pending owner persistent cloud hosting authorization/credentials (`Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, `render.yaml` Blueprint with `/readyz`, and `scripts/backup_restore.sh` verified locally).*

---

## Product Screenshots (Captured in Real Chromium Playwright E2E)

| Auth & Onboarding | Genie Negotiator Meal Plans | Grounded Comparison & Rich Chat |
|---|---|---|
| ![Auth](docs/screenshots/auth-desktop.png) | ![Meal Plans](docs/screenshots/meal-plan-desktop.png) | ![Comparison](docs/screenshots/comparison-chat-desktop.png) |

| ConfirmLock Preview & Live Cart | Genie Shield 8/8 Safety Modal | Tracking & Decision Receipt |
|---|---|---|
| ![Workspace](docs/screenshots/workspace-preview-desktop.png) | ![Genie Shield](docs/screenshots/safety-modal-desktop.png) | ![Orders](docs/screenshots/orders-tracking-desktop.png) |

---

## Measured Evaluation & Performance Progression (V1.1 → V2.0 → V3.0)

All three runs executed against real PostgreSQL 16 (`120` restaurants / `3,000` dishes, unmodified `data/intents.json`) using the exact same provider & model (`openrouter` / `nvidia/nemotron-3.5-lightning`, fresh isolated evaluator account per intent):

| Metric | V1.1 (`evals/results/v1_1/`) | V2.0 (`evals/results/v2_0/`) | V3.0 (`evals/results/`) |
|---|---|---|---|
| **Official 40 Intents Passed** | 40 / 40 (100.0%) | 40 / 40 (100.0%) | **40 / 40 (100.0%)** |
| **Constraint Violations** | 0 (0.0%) | 0 (0.0%) | **0 (0.0%)** |
| **Unauthorized Orders (Turn 1)** | 0 | 0 | **0** |
| **Duplicate Orders** | 0 | 0 | **0** |
| **Provider Errors** | 0 | 0 | **0** |
| **Mean End-to-End Latency** | 11,371.7 ms | 7,963.6 ms | **5,031.9 ms** (-36.8% vs V2.0, -55.7% vs V1.1) |
| **P95 End-to-End Latency** | 27,723.1 ms | 15,713.1 ms | **12,149.4 ms** (-22.7% vs V2.0, -56.2% vs V1.1) |
| **Catalogue Cache Hit Rate** | 44.21% | 53.51% | **55.47%** |
| **Independent 100-Scenario Stress (Deterministic)** | — | 100 / 100 | **100 / 100 (100.0%, 4.05s)** |
| **Independent 12-Scenario Real-LLM Suite** | — | 12 / 12 (9.96s avg) | **12 / 12 (100.0%, 5.50s avg, 0 violations)** |
| **PostgreSQL Backend & Adversarial Suite** | 30 / 30 | 39 / 39 | **48 / 48 (8.01s)** |
| **Chromium Playwright E2E (4 Viewports)** | Passed | Passed (0 console errors) | **Passed (34.6s, 0 console errors)** |

> *Measurement note:* V2.0 and V3.0 both ran `--concurrency 3` on `nvidia/nemotron-3.5-lightning` on the same machine; upstream provider latency variance contributes alongside deterministic Express fast paths (53.9ms–68.0ms) and higher catalogue cache hit rate (55.47%).

---

## Production Reliability, Load Test, Backup/Restore & MCP Apps Verification

### 1. Reproducible Backend Load Test (`scripts/load_test.py` → `evals/results/load_test_v3.json`)
Executed locally against PostgreSQL 16 with isolated evaluator accounts, zero paid LLM calls, and **3× simultaneous duplicate placement attempts on the exact same `confirmation_id`** per virtual user:

| Virtual Users | Total Requests | RPS | Mean Latency | P95 Latency | P99 Latency | Orders Placed | Duplicate Orders | Errors | Violations |
|---|---|---|---|---|---|---|---|---|---|
| **10 VUs** | 90 | 61.25 | 191.16 ms | 403.14 ms | 475.55 ms | **10 / 10** | **0** | **0 (0.0%)** | **0** |
| **25 VUs** | 225 | 102.49 | 361.25 ms | 771.44 ms | 809.09 ms | **25 / 25** | **0** | **0 (0.0%)** | **0** |
| **50 VUs** | 450 | 104.09 | 596.10 ms | 1,190.24 ms | 1,385.45 ms | **50 / 50** | **0** | **0 (0.0%)** | **0** |

*Disclosure:* Local load-test results verify transactional concurrency safety and latency under local hardware conditions, not global cloud production capacity.

### 2. PostgreSQL Backup & Isolated Restore (`scripts/backup_restore.sh` & [docs/BACKUP_AND_ROLLBACK.md](docs/BACKUP_AND_ROLLBACK.md))
- Created custom-format `pg_dump` (`147 KB`) and restored into an isolated verification schema (active `public` schema untouched).
- Caught and resolved a real `pg_dump` v17 client → PostgreSQL 16 server `SET transaction_timeout = 0` restore incompatibility.
- Verified exact restored counts: `restaurants=120`, `dishes=3000`, `alembic_version=0004_v3_0_production`, `users=92`, `orders=7`.

### 3. Independent MCP Apps & Scoped MCP Verification (`scripts/verify_mcp_apps.py` → `evals/results/mcp_apps_verification_v3.json`)
- **Verified over live Streamable HTTP `/mcp` (official Python MCP SDK):**
  - Resource discovery & retrieval for all 5 `ui://twiggy-genie/*` resources (`text/html;profile=mcp-app`)
  - Strict empty CSP (`connectDomains: []`, `resourceDomains: []`) and zero embedded tokens/URLs
  - Tool-to-UI `_meta.ui.resourceUri` associations (`search_restaurants`, `view_cart`, `preview_order`, `track_order`)
  - Structured JSON fallback on all 10 tools for hosts without MCP Apps UI rendering
  - Least-privilege scoped token enforcement (`INSUFFICIENT_SCOPE` blocking `place_order` when `orders:place` is omitted)
- **Honest Disclosure:** Interactive iframe rendering inside external desktop GUI hosts (MCP Inspector UI / Claude Desktop / Cursor) requires manual verification on an interactive desktop host after public HTTPS deployment.

---

## Genuine Defects Caught & Fixed During V3.0 Hardening

1. **Group Checkout Concurrency & Stale Member Safety (`backend/app/groups.py`):** V3.0 audit found `approve_group_order_service` lacked `FOR UPDATE` locking on `Confirmation`, lacked idempotent replay on already-consumed confirmations, and did not re-check member allergy changes after preview. Hardened with `FOR UPDATE` locking, idempotent replay, live member/shared policy & restaurant revalidation, plus host-only member removal and budget update invalidation.
2. **PostgreSQL 17 Client → PostgreSQL 16 Restore Incompatibility (`scripts/backup_restore.sh`):** Running `VERIFY_RESTORE=1 ./scripts/backup_restore.sh` revealed `pg_dump` 17 emitted `SET transaction_timeout = 0;` which PostgreSQL 16 rejected on restore. Fixed cleanly and verified full isolated restoration.
3. **Load Test Endpoint & 4xx Detection (`scripts/load_test.py`):** First load-test run reported `0` errors because it hit `/api/orders/place` (404) while counting only `>=500` errors. Inspecting `orders_placed: 0` in JSON caught the mismatch immediately; fixed to call `POST /api/orders/approve`, treat any `>=400` as an error, and verified `85/85` atomic orders with `0` duplicates across `255` concurrent placement attempts.

---

## Local Setup & Verification Commands

Copy `.env.example` to `.env` (never commit `.env`), set `DATABASE_URL`, `JWT_SECRET`, `LLM_PROVIDER=openrouter`, `LLM_MODEL=nvidia/nemotron-3.5-lightning`, and `LLM_API_KEY`.

```bash
# 1. Verify unmodified dataset SHA-256 + migrate (0001 -> 0004) + seed
.venv/bin/python scripts/download_dataset.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py

# 2. Lint + 48-test PostgreSQL security, commerce, V2.0 & V3.0 suite
.venv/bin/ruff check backend migrations scripts evals
.venv/bin/pytest -v backend/tests

# 3. Backup & isolated PostgreSQL restore check
VERIFY_RESTORE=1 ./scripts/backup_restore.sh

# 4. Official 40-intent live LLM eval + 100-deterministic & 12-LLM stress suites
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python evals/run_evals.py --concurrency 3
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python evals/stress_suite.py --mode both

# 5. Live MCP smoke + MCP Apps + 50-VU load test + Chromium Playwright E2E
.venv/bin/python scripts/smoke_mcp.py --base-url http://127.0.0.1:8000
.venv/bin/python scripts/verify_mcp_apps.py --base-url http://127.0.0.1:8000
.venv/bin/python scripts/load_test.py --base-url http://127.0.0.1:8000 --stages 10,25,50
cd web && npm run typecheck && npm run build && BASE_URL=http://127.0.0.1:3000 API_URL=http://127.0.0.1:8000 npx playwright test
```

---

## Security Audit Summary & Honest Limitations

- **Secret Hygiene:** Static scan across 163 workspace files (excluding gitignored `.env`) and Git history → **0 real secrets leaked**. (Owner should confirm previously exposed keys from earlier setup were rotated and update local `.env` `LLM_MODEL` from retired `google/gemini-2.5-flash` to `nvidia/nemotron-3.5-lightning`.)
- **Dependency Audit (`npm audit --omit=dev`):** Reports 1 high + 1 moderate advisory in Next.js 15.5.31's build-time transitive `postcss` dependency (mitigated because Twiggy Genie never compiles untrusted CSS; upgrading to Next 16 is a breaking major change deferred post-submission).
- **Simulated Commerce Boundary:** No real payments, live restaurant POS integrations, kitchens, or couriers are connected; `POST /api/eval/token` is strictly locked to the `SIMULATION` provider. SafeCart checks catalogue-declared allergen metadata only (not a medical/cross-contact guarantee).
- **Public Cloud Deployment:** Ready via `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, and `render.yaml`, awaiting owner persistent hosting credentials (required through 31 Jan 2027).

---

## AI Usage Log (Mandatory Truthful Disclosure)

| Date | AI Tool | Work Assisted | Human Verification / Correction | Evidence |
|---|---|---|---|---|
| 26 Dec 2026 | ChatGPT | Initial competition analysis, architecture planning, handoff specs, dataset audit | Spec reviewed & accepted by participant | `specs/` |
| 26 Dec 2026 | Claude | Scope discipline & three binding safety rules (no model `place_order`, DB-persisted chat restrictions, truthful AI log) | Safety principles locked by participant | [AGENTS.md](AGENTS.md) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V1.0 & V1.1 (FastAPI, PostgreSQL 16, SafeCart, ConfirmLock, `/mcp`, LangGraph, 6-provider LLM, cache, memory, Next.js 15 UI, 30 Postgres tests, 40/40 live evals). | Tagged `v1.1-baseline` (`6711d34`); pending participant code review | `pytest` (30/30), `evals/results/v1_1/` (40/40) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V2.0 (Optimizer, What-If, Express, Decision Receipts, Idempotency, Compass, Group Dining, Genie Shield 8/8, MCP Apps, PWA, Voice, 100-stress + 12-LLM suites). | Tagged `v2.0-baseline` (`7ab40a8`); pending participant code review | `pytest` (39/39), `evals/results/v2_0/` (40/40) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | **Built V3.0 Production Edition:** Migration `0004_v3_0_production`, Genie Food Passport (4 layers, snapshots, conflict detection, PII-free export, non-weakening import), Pareto-frontier Genie Negotiator with verified trade-offs, refined What-If, Genie Autopilot (saved plans, never auto-orders), Genie Rescue state machine, Genie Trust provenance & fail-safe uncertainty, Scoped MCP credentials (`mcp_access_tokens` + `INSUFFICIENT_SCOPE`), Group Dining `FOR UPDATE` hardening & member removal, Commercial Provider abstraction, OpenTelemetry observability & `/healthz`/`/readyz`/`/api/ops/metrics`, Devanagari Hindi rules, WCAG 2.2 AA polish, GitHub Actions CI, PostgreSQL backup/restore script, 50-VU load test, and independent MCP Apps verifier. Caught & fixed group approval concurrency/stale-member gap, PG17→PG16 restore compatibility, and load-test approval route. | **Pending participant code review, `.env` model update / key rotation confirmation, persistent cloud deployment, manual incognito/mic/MCP-GUI verification, and manual competition submission** | `pytest` (48/48), `eval_results.json` (40/40, 5.03s mean), `stress_deterministic_100.json` (100/100), `stress_independent_llm.json` (12/12), `load_test_v3.json` (50 VUs, 0 dup/err), `mcp_apps_verification_v3.json` (6/6), Playwright E2E (0 console errors), `backup_restore.sh` |
