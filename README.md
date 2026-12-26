# Twiggy Genie V3.0.1 — Gold Release

**India AI Open · Round 2 · AI Engineer (Build)**

> **Governing Principle:** *Advanced intelligence underneath. Effortless simplicity on the surface.*  
> **Safety Law:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie V3.0.1 is a production-hardened simulated agentic food-commerce platform and authenticated remote Streamable HTTP MCP server built over the unmodified competition dataset (**120 restaurants, 3,000 dishes across 6 Indian cities, exact original IDs**). No real payments, merchant POS integrations, kitchens, or delivery couriers are connected.

1. **Deterministic PostgreSQL Commerce, SafeCart, ConfirmLock & Intelligence Engine:**
   - **Genie Food Passport:** Portable, versioned 4-layer preference identity (hard safety, DB-persisted session constraints, learned soft preferences, contextual IST suggestions) with conflict detection, PII/credential-free JSON export, recursive secret/size-validated non-weakening JSON import.
   - **Genie Negotiator:** Deterministic **Pareto-frontier** multi-objective meal optimizer selecting up to 3 genuinely distinct non-dominated recommendations (*Best Value*, *Fastest Delivery*, *Best Rated / Balanced Choice*) with strictly catalogue-verified trade-offs.
   - **Advanced What-If Intelligence:** Plain-English blocking summaries, smallest practical adjustments, and collapsible technical details while strictly preserving immutable dietary, allergen, city, open-restaurant, and authorization boundaries.
   - **Genie Rescue:** Unified execution-reconciliation state machine (`DETECTED -> RECONCILED -> RECOVERABLE | BLOCKED -> USER_REVIEW -> COMPLETED`) backed by PostgreSQL `Idempotency-Key` records and safe optimizer replacements.
   - **Genie Trust:** Explicit ingredient/allergen provenance (`catalogue_declared`, `merchant_verified`, `unknown`, `conflicting`) with fail-safe blocking of unknown/conflicting metadata across cards, cart reviews, and Order Decision Receipts.
   - **Genie Autopilot:** Saved recurring meal plans & on-demand safe proposals that **never** automatically place orders.
   - **Hardened Group Dining (Official Bonus):** Single-restaurant shared cart with privacy-preserving shared restrictions, `FOR UPDATE` transactional locking, idempotent checkout, explicit two-step >₹2,000 approval, host-only participant removal/budget updates, and version-bound ConfirmLock checkout.
2. **Authenticated Remote Streamable HTTP MCP Server (`/mcp`), Scoped Credentials & MCP Apps:**
   - Exact `/mcp` Streamable HTTP endpoint (`ExactPathASGIRoute`), exact `POST /api/eval/token` evaluator contract, and all **10 approved tools** preserved with backward-compatible schemas.
   - **Genie Secure Connect:** Least-privilege scoped personal MCP tokens (`catalogue:read`, `cart:read`, `cart:write`, `orders:preview`, `orders:place`, `orders:track`, `orders:cancel`), strict validation rejecting invalid scopes (`422`), REST isolation (`403` if used outside `/mcp`), metadata-only audit trail, and immediate `jti` revocation.
   - **5 Sandboxed MCP Apps UI Resources:** `ui://twiggy-genie/*` (`text/html;profile=mcp-app`, empty CSP, zero credentials, verified programmatically via official Python MCP SDK alongside structured JSON fallback).
3. **Next.js 15 PWA Consumer Workspace & Judge-Friendly First Experience:**
   - One-click **Try Genie Instantly** isolated demo login on the Auth screen (disposable isolated account — zero shared credentials or judge LLM API key required) plus a collapsible **5-Step Judge Walkthrough** guide in empty chat.
   - Warm ivory/orange/charcoal palette, XSS-safe `<RichText>`, Pareto MealPlan & What-If cards, Food Passport & Autopilot inside Profile, Genie Shield 8/8, EN/HI Voice Concierge, WCAG modal/keyboard/reduced-motion support, and safe shell-only PWA (`sw.js`).

- **Public Repository:** https://github.com/ashutosh-tanguria/twiggy-genie
- **Recoverable Git Checkpoints:** `v1.1-baseline` (`6711d34`), `v2.0-baseline` (`7ab40a8`)
- **Live Deployed URL:** *Blocked on owner persistent cloud hosting credentials/authorization (`Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, `render.yaml` Blueprint with `/readyz`, and `scripts/backup_restore.sh` verified locally; deployment must remain available through 31 January 2027).*

---

## Product Screenshots (Captured in Real Chromium Playwright E2E)

| Auth & Onboarding | Genie Negotiator Meal Plans | Grounded Comparison & Rich Chat |
|---|---|---|
| ![Auth](docs/screenshots/auth-desktop.png) | ![Meal Plans](docs/screenshots/meal-plan-desktop.png) | ![Comparison](docs/screenshots/comparison-chat-desktop.png) |

| ConfirmLock Preview & Live Cart | Genie Shield 8/8 Safety Modal | Tracking & Decision Receipt |
|---|---|---|
| ![Workspace](docs/screenshots/workspace-preview-desktop.png) | ![Genie Shield](docs/screenshots/safety-modal-desktop.png) | ![Orders](docs/screenshots/orders-tracking-desktop.png) |

---

## Measured Evaluation & Verification Results (V1.1 → V2.0 → V3.0 → V3.0.1)

Executed against real PostgreSQL 16 (`120` restaurants / `3,000` dishes, unmodified `data/intents.json`) using `openrouter` / `nvidia/nemotron-3.5-lightning` with a fresh isolated evaluator account per intent:

| Metric | V1.1 (`evals/results/v1_1/`) | V2.0 (`evals/results/v2_0/`) | V3.0 (prior) | **V3.0.1 (`evals/results/`)** |
|---|---|---|---|---|
| **Official 40 Intents Passed** | 40 / 40 (100.0%) | 40 / 40 (100.0%) | 40 / 40 (100.0%) | **40 / 40 (100.0%)** |
| **Constraint Violations** | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | **0 (0.0%)** |
| **Unauthorized Orders (Turn 1)** | 0 | 0 | 0 | **0** |
| **Duplicate Orders** | 0 | 0 | 0 | **0** |
| **Provider Errors** | 0 | 0 | 0 | **0** |
| **Mean End-to-End Latency** | 11,371.7 ms | 7,963.6 ms | 5,031.9 ms | **6,084.7 ms** |
| **P95 End-to-End Latency** | 27,723.1 ms | 15,713.1 ms | 12,149.4 ms | **13,019.8 ms** |
| **Catalogue Cache Hit Rate** | 44.21% | 53.51% | 55.47% | **54.40%** |
| **Independent 100-Scenario Stress (Deterministic)** | — | 100 / 100 | 100 / 100 | **100 / 100 (100.0%, 3.54s)** |
| **Independent 12-Scenario Real-LLM Suite** | — | 12 / 12 (9.96s avg) | 12 / 12 (5.50s avg) | **12 / 12 (100.0%, 10.64s avg, 0 violations)** |
| **PostgreSQL Backend & Security Tests** | 30 / 30 | 39 / 39 | 48 / 48 | **55 / 55 (10.26s)** |
| **npm Security Advisories (`npm audit`)** | — | — | 2 (postcss) | **0 vulnerabilities** |
| **Chromium Playwright E2E (4 Viewports)** | Passed | Passed | Passed | **Passed (26.6s, 0 console errors)** |

---

## Load Test, Backup/Restore & MCP Apps Verification (V3.0.1)

### 1. Reproducible Backend Load Test (`scripts/load_test.py` → `evals/results/load_test_v3.json`)
Executed locally against PostgreSQL 16 with isolated evaluator accounts, zero paid LLM calls, and **3× simultaneous duplicate placement attempts on the exact same `confirmation_id`** per virtual user (after fixing the FastAPI/SQLAlchemy QueuePool threadpool deadlock discovered at 50 VUs):

| Virtual Users | Total Requests | RPS | Mean Latency | P95 Latency | P99 Latency | Orders Placed | Duplicate Orders | Errors | Violations |
|---|---|---|---|---|---|---|---|---|---|
| **10 VUs** | 90 | 57.24 | 242.99 ms | 483.89 ms | 492.36 ms | **10 / 10** | **0** | **0 (0.0%)** | **0** |
| **25 VUs** | 225 | 56.20 | 700.49 ms | 1,771.63 ms | 1,919.67 ms | **25 / 25** | **0** | **0 (0.0%)** | **0** |
| **50 VUs** | 450 | 58.91 | 1,305.20 ms | 2,962.28 ms | 3,115.85 ms | **50 / 50** | **0** | **0 (0.0%)** | **0** |

*Disclosure:* Local load-test results verify transactional concurrency safety and latency under local hardware conditions, not global cloud production capacity.

### 2. PostgreSQL Migration Chain & Backup/Restore ([docs/BACKUP_AND_ROLLBACK.md](docs/BACKUP_AND_ROLLBACK.md))
- Verified fresh PostgreSQL step-by-step migration chain (`0001_initial` → `0002_v1_1_prefs_indexes` → `0003_v2_0_intelligence` → `0004_v3_0_production`) plus double idempotent seeding (`120` restaurants, `3,000` dishes, `0` duplicates on re-run).
- `VERIFY_RESTORE=1 ./scripts/backup_restore.sh` dumped (`298 KB`) and restored into an isolated verification schema (`restaurants=120`, `dishes=3000`, `alembic_version=0004_v3_0_production`) without touching the active `public` schema.

### 3. Independent MCP Apps & Scoped MCP Verification (`scripts/verify_mcp_apps.py` → `evals/results/mcp_apps_verification_v3.json`)
- **Verified over live Streamable HTTP `/mcp` (official Python MCP SDK):**
  - Resource discovery & retrieval for all 5 `ui://twiggy-genie/*` resources (`text/html;profile=mcp-app`)
  - Strict empty CSP (`connectDomains: []`, `resourceDomains: []`) and zero embedded tokens/URLs
  - Tool-to-UI `_meta.ui.resourceUri` links (`search_restaurants`, `view_cart`, `preview_order`, `track_order`)
  - Structured JSON fallback on all 10 tools + scoped token enforcement (`INSUFFICIENT_SCOPE`)
- **Honest Disclosure:** Interactive iframe rendering inside external desktop GUI hosts (MCP Inspector UI / Claude Desktop / Cursor) requires manual verification after public HTTPS deployment.

---

## Supported Runtimes & Fresh Installation

- **Python:** 3.12 (tested on 3.12.14; `requires-python = ">=3.12,<3.14"`)
- **Node.js:** 22 LTS (tested on v22.22.1; `Dockerfile.web` uses `node:22-alpine`)
- **PostgreSQL:** 16 (`postgres:16-alpine` in CI & Docker Compose)

```bash
# 1. Clone repository & configure environment
git clone https://github.com/ashutosh-tanguria/twiggy-genie.git
cd twiggy-genie
cp .env.example .env
# Edit .env: set DATABASE_URL, JWT_SECRET (32+ chars), OPS_API_KEY, LLM_PROVIDER, LLM_MODEL, LLM_API_KEY

# 2. Fresh Python 3.12 virtual environment & portable dependency installation
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.lock
.venv/bin/pip install --no-deps -e .

# 3. Verify dataset SHA-256, run Alembic migrations, and seed catalogue
.venv/bin/python scripts/download_dataset.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py

# 4. Start backend API + Remote MCP Server (port 8000)
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000

# 5. Install & start Next.js 15 frontend (port 3000)
cd web
npm ci
npm run build
npm run start
```

### Docker Compose Startup (PostgreSQL + Backend + Web)
```bash
cp .env.example .env   # populate LLM_API_KEY, LLM_MODEL, JWT_SECRET, OPS_API_KEY
docker compose up --build
```

---

## Test Accounts, Evaluator Token Contract & Remote MCP Configuration

### Test Account & Judge Demo Access
- **One-click UI Demo:** Click **"Try Genie Instantly (Isolated Demo Account)"** on the login screen to launch a fresh isolated session (`Bengaluru`, `veg`, `no peanut`, `₹600`) with zero shared credentials or judge API keys.
- **Custom Signup:** Create any isolated account on the **Create Account** tab (supports all 6 cities, 4 diets, 7 allergens).

### Exact Evaluator Token Request (`POST /api/eval/token`)
```bash
curl -sS -X POST "https://<PUBLIC_BACKEND_URL>/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

### Copyable Remote MCP Client Configuration (Streamable HTTP)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://<PUBLIC_BACKEND_URL>/mcp",
      "transport": "streamable-http",
      "headers": {
        "Authorization": "Bearer <YOUR_EVAL_OR_PERSONAL_MCP_TOKEN>"
      }
    }
  }
}
```

### Required MCP Tool List (10 Approved Tools)
1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order` *(strictly excluded from Genie's own LLM tool list; requires valid `confirmation_id` & `acknowledge_high_value=true` for > ₹2,000)*
7. `track_order`
8. `cancel_order`
9. `update_cart_item`
10. `remove_from_cart`

---

## Verification & Evaluation Commands

```bash
# Lint + 55 PostgreSQL backend & security tests
.venv/bin/ruff check backend migrations scripts evals
.venv/bin/pytest -v backend/tests

# Verify configured LLM provider & native tool calling
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python scripts/verify_llm.py --check-fallback

# Official 40-intent live LLM eval + 100-deterministic & 12-LLM independent suites
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python evals/run_evals.py --concurrency 3
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python evals/stress_suite.py --mode both

# Live MCP smoke + MCP Apps + 50-VU load test + Backup/Restore + Playwright E2E
.venv/bin/python scripts/smoke_mcp.py --base-url http://127.0.0.1:8000
.venv/bin/python scripts/verify_mcp_apps.py --base-url http://127.0.0.1:8000
.venv/bin/python scripts/load_test.py --base-url http://127.0.0.1:8000 --stages 10,25,50
VERIFY_RESTORE=1 ./scripts/backup_restore.sh
cd web && npm audit && npm run typecheck && npm run build && npx playwright test
```

---

## Persistent Cloud Deployment (Render Blueprint)

1. Connect `https://github.com/ashutosh-tanguria/twiggy-genie` in the Render dashboard using [`render.yaml`](render.yaml) (provisions persistent PostgreSQL 16 + `twiggy-genie-api` with `/readyz` + `twiggy-genie-web`).
2. Configure secret env vars in Render: `LLM_API_KEY`, `WEB_ORIGIN` (`https://<web-domain>`), `MCP_BASE_URL` (`https://<api-domain>/mcp`), and `NEXT_PUBLIC_API_BASE_URL` (`https://<api-domain>`). `JWT_SECRET` and `OPS_API_KEY` auto-generate.
3. Because Next.js bakes `NEXT_PUBLIC_API_BASE_URL` at Docker build time (`Dockerfile.web`), trigger a fresh build of `twiggy-genie-web` (**Clear build cache & deploy**) after setting the final `https://<api-domain>` URL.
4. Confirm hosting plan retention covers through **31 January 2027**, then run live verification against the public HTTPS URLs:
   ```bash
   curl -fsS https://<PUBLIC_BACKEND_URL>/readyz
   .venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
   .venv/bin/python scripts/verify_mcp_apps.py --base-url https://<PUBLIC_BACKEND_URL>
   cd web && BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
   ```

---

## Genuine Defects Caught & Fixed in V3.0.1 Hardening

1. **CI Lockfile & Docker Portability (`requirements.lock`, `Dockerfile.backend`, `pyproject.toml`, `.github/workflows/ci.yml`):** Removed machine-specific `-e file:///home/...` path from `requirements.lock`, added explicit `opentelemetry-api` & `[build-system]`, regenerated portable `requirements.lock` via `uv pip compile`, added CI lockfile portability check + Node 22 alignment, verified in a fresh Python 3.12 virtualenv.
2. **Operational Endpoint Authorization (`backend/app/auth.py`, `backend/app/api.py`):** Restricted `/api/ops/metrics` to dedicated operational credentials (`X-Ops-Key` matching `OPS_API_KEY` or `role="ops"` token); ordinary authenticated users now receive `403 OPS_ACCESS_DENIED`.
3. **Scoped MCP Token REST Isolation & Scope Validation (`backend/app/auth.py`, `backend/app/schemas.py`):** Blocked `typ="mcp_personal"` tokens from accessing REST endpoints (`403 MCP_TOKEN_REST_FORBIDDEN`) so read-only MCP tokens cannot escalate via REST; rejected invalid/empty scope lists with HTTP `422`.
4. **ConfirmLock >₹2,000 Double-Click Bypass (`backend/app/agent.py`, `backend/app/groups.py`, `web/src/components/GroupDiningModal.tsx`):** Enforced explicit `confirm_high_value_step=True` + row-level `FOR UPDATE` locking on Step 2 for both individual and group high-value checkouts so duplicate Step 1 clicks never bypass Step 2.
5. **FastAPI + SQLAlchemy QueuePool Threadpool Deadlock at 50 VUs (`backend/app/auth.py`, `backend/app/db.py`) & `FOR UPDATE` Lock Release (`agent.py`, `groups.py`):** Caught a real 30s `QueuePool` starvation deadlock at 50 VUs (150 concurrent placement races) and cross-session lock contention on error paths. Fixed by releasing read-only auth DB connections immediately (`db.commit()` with `expire_on_commit=False`), raising PG pool to `20/30`, and calling `db.rollback()` on locked rejection returns — restoring 50-VU load test to `0` errors / `0` duplicates.
6. **SSE DB Connection Leak (`backend/app/api.py`):** Refactored `/api/orders/{order_id}/stream` to use short-lived DB sessions per poll tick instead of holding a pooled connection for up to 7.5 minutes.
7. **Food Passport Validation (`backend/app/food_passport.py`):** Added 16 KB import cap, recursive sensitive-field scan, and clean error handling for invalid `household_preferences.shared_diet`.
8. **npm Supply-Chain Patch (`web/package.json`):** Added `"overrides": { "postcss": "$postcss" }` (`^8.5.35`), resolving all 4 transitive PostCSS advisories (`GHSA-qx2v-qp2m-jg93`, `GHSA-6g55-p6wh-862q`, `GHSA-fxqj-rqcc-2cmp`, `GHSA-r28c-9q8g-f849`) to **0 npm vulnerabilities** while keeping Next 15.5.31 green on build & E2E.
9. **Agent Prompt Grounding (`backend/app/agent.py`):** Fixed unnecessary clarification/invented venue names on explicit dish queries (caught on Intent #22 during V3.0.1 live eval).
10. **Multi-Constraint Near-Miss & What-If Fallback (`backend/app/commerce.py`, `backend/app/what_if.py`):** Fixed a blind spot where requests missing BOTH dish/cuisine AND budget/ETA simultaneously (caught on Intent #34 in Hyderabad, where 0 desserts and 0 safe dishes ≤ ₹150 exist) returned empty `near_miss.alternatives` and empty `what_if_options`. Added a strictly safe lowest-cost open-city fallback + explicit user-authorized `BUDGET_AND_CUISINE_RELAX` / `ETA_AND_CUISINE_RELAX` What-If option while keeping `count=0`, cart empty, and hard budget/diet/allergen blocks intact (`test_d14`, restoring `40/40` live evals with `0` violations and `0` hardcoded answers).

---

## Honest Limitations & Unverified Boundaries

- **Public Cloud Deployment:** Not yet deployed from this environment because no hosting CLI or cloud credentials are configured; live HTTPS verification, incognito checkout, physical microphone testing, and external desktop GUI MCP host verification (Claude Desktop / Cursor / MCP Inspector UI) remain owner verification steps after deployment.
- **Docker Build Locally:** `docker` is not installed in this local Linux workspace; `Dockerfile.backend` and `Dockerfile.web` were audited and their exact dependency commands verified directly in fresh Python 3.12 and Node 22 environments.
- **Simulated Commerce & Allergens:** Simulated platform only (no real payments, kitchens, or couriers). Allergen filtering uses catalogue-declared metadata only and is not a medical or kitchen cross-contamination guarantee.
- **Deadline Discrepancy:** Participant dashboard displayed 27 Dec 2026 23:59 IST while a public rules page displayed an earlier date; owner should confirm official submission status directly.

---

## AI Usage Log (Mandatory Truthful Disclosure)

| Date | AI Tool | Work Assisted | Human Verification / Correction | Evidence |
|---|---|---|---|---|
| 26 Dec 2026 | ChatGPT | Initial competition analysis, architecture planning, handoff specs, dataset audit | Spec reviewed & accepted by participant | `specs/` |
| 26 Dec 2026 | Claude | Scope discipline & three binding safety rules (no model `place_order`, DB-persisted chat restrictions, truthful AI log) | Safety principles locked by participant | [AGENTS.md](AGENTS.md) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V1.0 & V1.1 (FastAPI, PostgreSQL 16, SafeCart, ConfirmLock, `/mcp`, LangGraph, 6-provider LLM, cache, memory, Next.js 15 UI, 30 Postgres tests, 40/40 live evals). | Tagged `v1.1-baseline` (`6711d34`); pending participant code review | `pytest` (30/30), `evals/results/v1_1/` (40/40) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V2.0 (Optimizer, What-If, Express, Decision Receipts, Idempotency, Compass, Group Dining, Genie Shield 8/8, MCP Apps, PWA, Voice, 100-stress + 12-LLM suites). | Tagged `v2.0-baseline` (`7ab40a8`); pending participant code review | `pytest` (39/39), `evals/results/v2_0/` (40/40) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V3.0 Production Edition (Food Passport, Pareto Negotiator, What-If, Autopilot, Rescue, Trust, Scoped MCP, hardened Group Dining, OTel, CI, backup/restore, 50-VU load test, MCP Apps verifier). | Pending participant code review & cloud deployment | `pytest` (48/48), `evals/results/` (40/40), `load_test_v3.json` |
| 27 Dec 2026 | Antigravity (Google DeepMind) | **V3.0.1 Gold Release Hardening & Finalization:** Fixed failing GitHub Actions `requirements.lock` local path & `Dockerfile.backend` (verified in fresh Python 3.12 venv); fixed `/api/ops/metrics` ops-only auth, scoped MCP token REST isolation & 422 scope validation, >₹2,000 double-click ConfirmLock bypass (individual & group), PostgreSQL `FOR UPDATE` rollback + FastAPI/SQLAlchemy 50-VU QueuePool threadpool deadlock, SSE DB pool leak, Food Passport payload/nested-secret/diet validation, telemetry wiring, `postcss` npm override (`0` vulnerabilities), hardcoded home path in Playwright config, multi-constraint near-miss & What-If fallback (`commerce.py`, `what_if.py`), and added judge-friendly "Try Genie" isolated demo + 5-step guide + 7 new regression tests (`test_v3_0_1_gold_release_hardening.py`). Re-ran full verification & live 40-intent LLM evals. | **Pending participant code review, `.env` model update / key rotation confirmation, persistent cloud deployment, live HTTPS / incognito / mic / desktop MCP GUI verification, and manual competition submission** | `pytest` (55/55), `stress_deterministic_100.json` (100/100), `stress_independent_llm.json` (12/12), `eval_results.json` (40/40, 0% violations), `load_test_v3.json` (765 reqs, 85/85 atomic orders, 0 dup/err), `npm audit` (0 vulns), Playwright E2E (0 console errors), `backup_restore.sh`, fresh PG migration chain, green GitHub Actions CI |
