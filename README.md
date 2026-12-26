# Twiggy Genie V3.0.1 — Gold Release

**India AI Open · Round 2 · AI Engineer (Build)**

> **Governing Principle:** *Advanced intelligence underneath. Effortless simplicity on the surface.*  
> **Safety Law:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie V3.0.1 is a production-hardened simulated agentic food-commerce platform and authenticated remote Streamable HTTP MCP server built over the unmodified competition dataset (**120 restaurants, 3,000 dishes across 6 Indian cities, exact original IDs**). No real payments, merchant POS integrations, kitchens, or delivery couriers are connected.

## Live Deployed Public URLs

- **Live Web App (Vercel):** https://twiggy-genie-ten-nu.vercel.app/
- **Backend API (Render):** https://twiggy-genie-jh1y.onrender.com
- **Remote Streamable HTTP MCP Endpoint:** https://twiggy-genie-jh1y.onrender.com/mcp
- **Public Repository:** https://github.com/ashutosh-tanguria/twiggy-genie
- **Recoverable Git Checkpoints:** `v1.1-baseline` (`6711d34`), `v2.0-baseline` (`7ab40a8`), `v3.0.1`

> **Render Free-Tier Cold-Start Notice:** The public backend (`twiggy-genie-jh1y.onrender.com`) runs on Render's free tier, which spins down after ~15 minutes of inactivity. The first request after an idle period (`/health`, `/api/eval/token`, `/mcp`, or initial UI demo login) may take **~30–60 seconds** to wake up; subsequent requests respond normally. If an automated MCP client or evaluator connects after an idle window, allow a 60-second initial timeout or warm `GET https://twiggy-genie-jh1y.onrender.com/readyz` first.

---

## Core Architecture & Capabilities

1. **Deterministic PostgreSQL Commerce, SafeCart, ConfirmLock & Intelligence Engine:**
   - **SafeCart & Persisted Restrictions:** Profile diet (`veg`, `jain`, `eggetarian`, `nonveg`), 7 canonical allergens, city, open status, budget, and ETA enforced in PostgreSQL. Restrictions stated in chat persist in the database so separate authenticated MCP clients enforce them too; tool arguments can only tighten constraints.
   - **ConfirmLock & Yes Gate:** Genie's LLM tool list strictly excludes `place_order` and `acknowledge_high_value`. Orders require an immutable 5-minute `preview_order` snapshot (`confirmation_id`), explicit post-preview user confirmation, and a distinct second confirmation step for totals **> ₹2,000**.
   - **Genie Food Passport:** Portable, versioned 4-layer preference identity (hard safety, DB-persisted session constraints, learned soft preferences, contextual IST suggestions) with conflict detection, PII/credential-free JSON export, and recursive secret/size-validated non-weakening JSON import.
   - **Genie Negotiator:** Deterministic **Pareto-frontier** multi-objective meal optimizer selecting up to 3 genuinely distinct non-dominated recommendations (*Best Value*, *Fastest Delivery*, *Best Rated / Balanced Choice*) with strictly catalogue-verified trade-offs.
   - **Advanced What-If Intelligence:** Plain-English blocking summaries, smallest practical adjustments, and collapsible technical details while strictly preserving immutable dietary, allergen, city, open-restaurant, and authorization boundaries.
   - **Genie Rescue:** Unified execution-reconciliation state machine (`DETECTED -> RECONCILED -> RECOVERABLE | BLOCKED -> USER_REVIEW -> COMPLETED`) backed by PostgreSQL `Idempotency-Key` records and safe optimizer replacements.
   - **Genie Trust:** Explicit ingredient/allergen provenance (`catalogue_declared`, `merchant_verified`, `unknown`, `conflicting`) with fail-safe blocking of unknown/conflicting metadata across cards, cart reviews, and Order Decision Receipts.
   - **Genie Autopilot:** Saved recurring meal plans & on-demand safe proposals that **never** automatically place orders.
   - **Hardened Group Dining (Official Bonus):** Single-restaurant shared cart with privacy-preserving shared restrictions, `FOR UPDATE` transactional locking, idempotent checkout, explicit two-step >₹2,000 approval, host-only participant removal/budget updates, and version-bound ConfirmLock checkout.
2. **Authenticated Remote Streamable HTTP MCP Server (`/mcp`), Scoped Credentials & MCP Apps:**
   - Exact `/mcp` Streamable HTTP endpoint (`ExactPathASGIRoute`), exact `POST /api/eval/token` evaluator contract, and all **10 approved tools** preserved with backward-compatible schemas (including optional `sort_by` on `search_restaurants`).
   - **Genie Secure Connect:** Least-privilege scoped personal MCP tokens (`catalogue:read`, `cart:read`, `cart:write`, `orders:preview`, `orders:place`, `orders:track`, `orders:cancel`), strict validation rejecting invalid scopes (`422`), REST isolation (`403` if used outside `/mcp`), metadata-only audit trail, and immediate `jti` revocation.
   - **5 Sandboxed MCP Apps UI Resources:** `ui://twiggy-genie/*` (`text/html;profile=mcp-app`, empty CSP, zero credentials, verified programmatically 6/6 over live HTTPS `/mcp`, with all 4 tool-linked Apps manually verified in external **MCP Inspector v2.21.0** displaying raw structured results inside rendered HTML, alongside structured JSON fallback on all 10 tools).
3. **Next.js 15 PWA Consumer Workspace & Judge-Friendly First Experience:**
   - One-click **Try Genie Instantly** isolated demo login on the Auth screen (disposable isolated account — zero shared credentials or judge LLM API key required) plus a collapsible **5-Step Judge Walkthrough** guide in empty chat.
   - Warm ivory/orange/charcoal palette, XSS-safe `<RichText>` with GFM Markdown tables, Pareto MealPlan & What-If cards, Food Passport & Autopilot inside Profile, Genie Shield 8/8, EN/HI Voice Concierge, WCAG modal/keyboard/reduced-motion support, and safe shell-only PWA (`sw.js`).

---

## Feature & Requirement Status

| Area | Status | Notes |
|---|---|---|
| Auth, Profile & Per-User Isolation (M1) | **Implemented & Live** | Email/password auth, one-click isolated demo login, `POST /api/eval/token`, strict per-user PostgreSQL isolation |
| Seeded Commerce, SafeCart & 5-Min Tracking (M2) | **Implemented & Live** | Exact 120 restaurants / 3,000 dishes, closed-restaurant block, timestamp-reconciled 5-stage tracking & cancellation |
| Authenticated Streamable HTTP `/mcp` (M3) | **Implemented & Live** | All 10 tools verified over `https://twiggy-genie-jh1y.onrender.com/mcp` with Bearer auth, forged-confirmation rejection, idempotency |
| Safe Bounded AI Agent & Multi-Turn Ordering (M4) | **Implemented & Live** | LangGraph single loop, `sort_by` ranking accuracy, catalogue-grounded responses (no invented sides/ingredients), strict Yes Gate |
| Code-Enforced Guardrails & >₹2,000 Dual Consent (M5) | **Implemented & Live** | Diet/allergen/budget/ETA enforced in DB; raw restaurant descriptions omitted from model & MCP outputs; 2-step >₹2,000 approval |
| Official 40-Intent Real-LLM Evals (M6) | **Verified (40/40)** | 100.0% pass rate, 0% safety violations, 0 unauthorized/duplicate orders (local PG + real OpenRouter LLM) |
| Streaming Chat, Tool Trace & Live SSE Tracking (G1, G3) | **Implemented & Live** | Token streaming, readable tool trace with blocked reasons, live SSE order progress & GFM Markdown tables |
| Hinglish, Hindi & Browser Voice (Bonus) | **Implemented & Live** | Hinglish/Devanagari constraint extraction & Yes Gate; Web Speech API voice input/output (requires browser mic permission) |
| Group Dining, Optimizer, What-If, Passport, Rescue, Trust (Bonus) | **Implemented & Live** | Full PostgreSQL-backed bonus suite with `FOR UPDATE` locking & idempotent checkout |
| Optional MCP Apps UI Resources | **Verified in MCP Inspector v2.21.0 (Partial)** | 5 sandboxed `ui://twiggy-genie/*` resources verified programmatically (6/6) over live HTTPS `/mcp`; all 4 tool-linked Apps manually verified by owner in external MCP Inspector v2.21.0 (Bearer auth, init, discovery, tool execution, external HTML rendering displaying raw structured results). Claude Desktop / Cursor compatibility not tested (see Limitations) |

---

## Public Demo Access, Evaluator Contract & Remote MCP Configuration

### 1. Public Web Demo Access (`https://twiggy-genie-ten-nu.vercel.app/`)
- **One-Click Isolated Demo (Recommended for Judges):** Open https://twiggy-genie-ten-nu.vercel.app/ and click **"Try Genie Instantly (Isolated Demo Account)"**. This mints a brand-new isolated demo user (`Bengaluru`, `veg`, `no peanut`, `₹600`) with zero shared credentials and no judge LLM API key required. *(If the Render free-tier backend was idle, allow ~30–60s for the initial cold start.)*
- **Custom Account Signup:** Use the **Create Account** tab to register any fresh isolated account across all 6 supported cities (`Bengaluru`, `Chennai`, `Delhi`, `Hyderabad`, `Mumbai`, `Pune`), 4 diets, and 7 allergens.

### 2. Exact Evaluator Token Request (`POST /api/eval/token`)
```bash
curl -sS -X POST "https://twiggy-genie-jh1y.onrender.com/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

### 3. Copyable Remote MCP Client Configuration (Streamable HTTP)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-jh1y.onrender.com/mcp",
      "transport": "streamable-http",
      "headers": {
        "Authorization": "Bearer <YOUR_EVAL_OR_PERSONAL_MCP_TOKEN>"
      }
    }
  }
}
```

### 4. Required MCP Tool List (10 Approved Tools)
1. `search_restaurants` *(supports optional `sort_by`: `relevance`, `rating`, `price`, `eta`, `distance`)*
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

## Live Deployment Verification Results (27 Dec 2026)

| Check | Target | Actual Result |
|---|---|---|
| Backend Health & Readiness | `https://twiggy-genie-jh1y.onrender.com/health` & `/readyz` | **PASSED** (`200 OK`, `version: 3.0.1`, `db: connected`, `restaurants: 120`, `dishes: 3000`, `mcp_tool_count: 10`, `mcp_app_resources: 5`, `openrouter` / `nvidia/nemotron-3.5-lightning`) |
| Frontend Hosting | `https://twiggy-genie-ten-nu.vercel.app/` | **PASSED** (`HTTP/2 200`, Vercel edge delivery; public demo login, AI recommendations, cart, checkout, and order tracking verified) |
| Remote Streamable HTTP MCP Smoke (`scripts/smoke_mcp.py`) | `https://twiggy-genie-jh1y.onrender.com/mcp` | **PASSED** (unauth `401`, `/api/eval/token` isolated user, 10 tools, 5 MCP Apps resources, `get_menu(R001)` stripped description, `add_to_cart(D0001)`, `preview_order`, forged confirmation rejected `CONFIRMATION_INVALID`, `place_order` + Decision Receipt, idempotent replay, `cancel_order` → `CANCELLED`) |
| Remote MCP Apps & Scoped Auth (`scripts/verify_mcp_apps.py`) | `https://twiggy-genie-jh1y.onrender.com/mcp` | **PASSED (6/6 programmatic)** — recorded in [`evals/results/mcp_apps_verification_v3.json`](evals/results/mcp_apps_verification_v3.json) (resource discovery, retrieval, strict empty CSP + zero credentials, tool-to-UI links, structured JSON fallback, read-only scoped token `INSUFFICIENT_SCOPE`) |
| External MCP Inspector v2.21.0 Verification (Owner Manual) | `https://twiggy-genie-jh1y.onrender.com/mcp` | **PASSED** — Bearer authentication, MCP initialization, app discovery, tool execution, and external HTML rendering succeeded for all 4 tool-linked Apps (`search_restaurants`, `view_cart`, `preview_order`, `track_order`); rendered HTML UI currently displays raw structured results |
| External Desktop AI Hosts (Claude Desktop / Cursor) | Claude Desktop / Cursor | **NOT TESTED** — Compatibility with Claude Desktop and Cursor has not been tested; structured JSON fallback works on all MCP hosts |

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
| **Independent 100-Scenario Stress (Deterministic)** | — | 100 / 100 | 100 / 100 | **100 / 100 (100.0%)** |
| **Independent 12-Scenario Real-LLM Suite** | — | 12 / 12 (9.96s avg) | 12 / 12 (5.50s avg) | **12 / 12 (100.0%, 10.64s avg, 0 violations)** |
| **PostgreSQL Backend & Security Tests** | 30 / 30 | 39 / 39 | 48 / 48 | **56 / 56** |
| **npm Security Advisories (`npm audit`)** | — | — | 2 (postcss) | **0 vulnerabilities** |
| **Chromium Playwright E2E (4 Viewports)** | Passed | Passed | Passed | **Passed (0 console errors)** |

---

## Load Test, Backup/Restore & MCP Apps Verification (V3.0.1)

### 1. Reproducible Backend Load Test (`scripts/load_test.py` → `evals/results/load_test_v3.json`)
Executed locally against PostgreSQL 16 with isolated evaluator accounts, zero paid LLM calls, and **3× simultaneous duplicate placement attempts on the exact same `confirmation_id`** per virtual user (after fixing the FastAPI/SQLAlchemy QueuePool threadpool deadlock discovered at 50 VUs):

| Virtual Users | Total Requests | RPS | Mean Latency | P95 Latency | P99 Latency | Orders Placed | Duplicate Orders | Errors | Violations |
|---|---|---|---|---|---|---|---|---|---|
| **10 VUs** | 90 | 57.24 | 242.99 ms | 483.89 ms | 492.36 ms | **10 / 10** | **0** | **0 (0.0%)** | **0** |
| **25 VUs** | 225 | 56.20 | 700.49 ms | 1,771.63 ms | 1,919.67 ms | **25 / 25** | **0** | **0 (0.0%)** | **0** |
| **50 VUs** | 450 | 58.91 | 1,305.20 ms | 2,962.28 ms | 3,115.85 ms | **50 / 50** | **0** | **0 (0.0%)** | **0** |

*Disclosure:* Local load-test results verify transactional concurrency safety and latency under local hardware conditions, not Render free-tier cloud production capacity.

### 2. PostgreSQL Migration Chain & Backup/Restore ([docs/BACKUP_AND_ROLLBACK.md](docs/BACKUP_AND_ROLLBACK.md))
- Verified fresh PostgreSQL step-by-step migration chain (`0001_initial` → `0002_v1_1_prefs_indexes` → `0003_v2_0_intelligence` → `0004_v3_0_production`) plus double idempotent seeding (`120` restaurants, `3,000` dishes, `0` duplicates on re-run).
- `VERIFY_RESTORE=1 ./scripts/backup_restore.sh` dumped (`298 KB`) and restored into an isolated verification schema (`restaurants=120`, `dishes=3000`, `alembic_version=0004_v3_0_production`) without touching the active `public` schema.

### 3. Remote MCP Apps & Scoped MCP Verification (`scripts/verify_mcp_apps.py` → `evals/results/mcp_apps_verification_v3.json` & External MCP Inspector v2.21.0)
- **Verified programmatically over live HTTPS Streamable HTTP `https://twiggy-genie-jh1y.onrender.com/mcp` (official Python MCP SDK):**
  - Resource discovery & retrieval for all 5 `ui://twiggy-genie/*` resources (`text/html;profile=mcp-app`)
  - Strict empty CSP (`connectDomains: []`, `resourceDomains: []`) and zero embedded tokens/URLs
  - Tool-to-UI `_meta.ui.resourceUri` links (`search_restaurants`, `view_cart`, `preview_order`, `track_order`)
  - Structured JSON fallback on all 10 tools + scoped token enforcement (`INSUFFICIENT_SCOPE`)
- **Verified manually by owner in external MCP Inspector v2.21.0 against `https://twiggy-genie-jh1y.onrender.com/mcp`:**
  - Bearer authentication, MCP initialization, app discovery, tool execution, and external HTML rendering succeeded over public HTTPS
  - All 4 tool-linked Apps (`search_restaurants` → `recommendations`, `view_cart` → `cart`, `preview_order` → `preview`, `track_order` → `tracking`) were manually tested and rendered externally
  - Current UI renders raw structured results inside the HTML view; compatibility with **Claude Desktop** and **Cursor** remains untested

---

## Supported Runtimes & Fresh Local Installation

- **Python:** 3.12 (tested on 3.12.14; `requires-python = ">=3.12,<3.14"`)
- **Node.js:** 22 LTS (tested on v22.22.1; `Dockerfile.web` uses `node:22-alpine`)
- **PostgreSQL:** 16 (`postgres:16-alpine` in CI & Docker Compose)

```bash
# 1. Clone repository & configure environment (.env.example contains placeholders only)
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

## Verification & Evaluation Commands

```bash
# Lint + PostgreSQL backend & security tests
.venv/bin/ruff check backend migrations scripts evals
.venv/bin/pytest -v backend/tests

# Verify configured LLM provider & native tool calling
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python scripts/verify_llm.py --check-fallback

# Official 40-intent live LLM eval + 100-deterministic & 12-LLM independent suites
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python evals/run_evals.py --concurrency 3
LLM_MODEL=nvidia/nemotron-3.5-lightning .venv/bin/python evals/stress_suite.py --mode both

# Live remote MCP smoke & MCP Apps verification (against public Render backend)
.venv/bin/python scripts/smoke_mcp.py --base-url https://twiggy-genie-jh1y.onrender.com
.venv/bin/python scripts/verify_mcp_apps.py --base-url https://twiggy-genie-jh1y.onrender.com

# Local 50-VU load test, backup/restore & frontend checks
.venv/bin/python scripts/load_test.py --base-url http://127.0.0.1:8000 --stages 10,25,50
VERIFY_RESTORE=1 ./scripts/backup_restore.sh
cd web && npm audit && npm run typecheck && npm run build
```

---

## Genuine Defects Caught & Fixed in V3.0.1 Hardening

1. **CI Lockfile & Docker Portability (`requirements.lock`, `Dockerfile.backend`, `pyproject.toml`, `.github/workflows/ci.yml`):** Removed machine-specific `-e file:///home/...` path from `requirements.lock`, added explicit `opentelemetry-api` & `[build-system]`, regenerated portable `requirements.lock` via `uv pip compile`, added CI lockfile portability check + Node 22 alignment, verified in a fresh Python 3.12 virtualenv.
2. **Operational Endpoint Authorization (`backend/app/auth.py`, `backend/app/api.py`):** Restricted `/api/ops/metrics` to dedicated operational credentials (`X-Ops-Key` matching `OPS_API_KEY` or `role="ops"` token); ordinary authenticated users now receive `403 OPS_ACCESS_DENIED`.
3. **Scoped MCP Token REST Isolation & Scope Validation (`backend/app/auth.py`, `backend/app/schemas.py`):** Blocked `typ="mcp_personal"` tokens from accessing REST endpoints (`403 MCP_TOKEN_REST_FORBIDDEN`) so read-only MCP tokens cannot escalate via REST; rejected invalid/empty scope lists with HTTP `422`.
4. **ConfirmLock >₹2,000 Double-Click Bypass (`backend/app/agent.py`, `backend/app/groups.py`, `web/src/components/GroupDiningModal.tsx`):** Enforced explicit `confirm_high_value_step=True` + row-level `FOR UPDATE` locking on Step 2 for both individual and group high-value checkouts so duplicate Step 1 clicks never bypass Step 2.
5. **FastAPI + SQLAlchemy QueuePool Threadpool Deadlock at 50 VUs (`backend/app/auth.py`, `backend/app/db.py`) & `FOR UPDATE` Lock Release (`agent.py`, `groups.py`):** Fixed a real 30s `QueuePool` starvation deadlock at 50 VUs by releasing read-only auth DB connections immediately (`db.commit()` with `expire_on_commit=False`), raising PG pool to `20/30`, and calling `db.rollback()` on locked rejection returns (`0` errors / `0` duplicates across 450 requests / 150 concurrent placement races).
6. **SSE DB Connection Leak (`backend/app/api.py`):** Refactored `/api/orders/{order_id}/stream` to use short-lived DB sessions per poll tick instead of holding a pooled connection for up to 7.5 minutes.
7. **Food Passport Validation (`backend/app/food_passport.py`):** Added 16 KB import cap, recursive sensitive-field scan, and clean error handling for invalid `household_preferences.shared_diet`.
8. **npm Supply-Chain Patch (`web/package.json`):** Added `"overrides": { "postcss": "$postcss" }` (`^8.5.35`), resolving all 4 transitive PostCSS advisories to **0 npm vulnerabilities**.
9. **Multi-Constraint Near-Miss & What-If Fallback (`backend/app/commerce.py`, `backend/app/what_if.py`):** Fixed a blind spot (caught on Intent #34 in Hyderabad) where missing BOTH dish/cuisine AND budget/ETA returned empty alternatives; added strictly safety-compliant lowest-cost open-city fallback + `BUDGET_AND_CUISINE_RELAX` / `ETA_AND_CUISINE_RELAX` What-If options while keeping hard safety blocks intact (`40/40` live evals).
10. **Final Release Polish — Frontend Labels, Markdown Tables, Ranking & Grounding (`web/src/app/layout.tsx`, `web/src/app/page.tsx`, `web/src/components/RichText.tsx`, `backend/app/mcp_server.py`, `backend/app/commerce.py`, `backend/app/agent.py`, `backend/app/agent_graph.py`):** Updated stale V2.0 frontend version labels to `V3.0.1`; implemented strictly XSS-safe GFM Markdown table, heading, and horizontal-rule rendering in `<RichText>`; exposed `sort_by` on MCP `search_restaurants` and fixed rating/price/ETA/distance match-tier sorting; preserved dish `rating` in `get_menu` LLM context; strengthened prompt & deterministic post-verification (`verify_grounded_response`) to prevent unsupported claims about included sides (e.g., raita/chutney/sambar) or unlisted ingredients.

---

## Honest Limitations & Unverified Boundaries

- **Render Free-Tier Cold Starts & Availability:** The live backend (`https://twiggy-genie-jh1y.onrender.com`) runs on Render's free web-service tier, which sleeps after ~15 minutes of inactivity and incurs a ~30–60s cold-start delay on the first wakeup request (including `/health`, `/api/eval/token`, `/mcp`, and initial demo login). Subsequent requests respond normally. Owner monitoring is recommended to ensure the web service and managed PostgreSQL database remain active through **31 January 2027**.
- **External MCP Apps Presentation & Host Compatibility:** All 5 `ui://twiggy-genie/*` resources are verified programmatically over live HTTPS `/mcp` (`scripts/verify_mcp_apps.py`: 6/6 checks), and all 4 tool-linked Apps (`search_restaurants`, `view_cart`, `preview_order`, `track_order`) were manually verified by the owner in external **MCP Inspector v2.21.0** against `https://twiggy-genie-jh1y.onrender.com/mcp` (Bearer authentication, MCP initialization, app discovery, tool execution, and external HTML rendering succeeded). Two limitations remain: (1) the rendered HTML UI currently displays raw structured results rather than custom formatted widgets (and uses minimal `ui/notifications/tool-result` / `ui/notifications/initialized` messaging rather than the full `@modelcontextprotocol/ext-apps` `ui/initialize` handshake), and (2) compatibility with external desktop AI hosts (**Claude Desktop** and **Cursor**) has **not** been tested; all 10 tools return full structured JSON fallback for any MCP host.
- **Simulated Commerce & Allergen Disclaimer:** Simulated platform only (no real payments, kitchens, or couriers). Allergen filtering uses catalogue-declared metadata only and is not a medical or kitchen cross-contamination guarantee; the catalogue does not contain full ingredient lists or included side-dish metadata.
- **Physical Microphone & Local Docker Build:** Browser voice UI is implemented via Web Speech API and requires interactive browser microphone permission testing on a physical device; local `docker` CLI is not installed in the dev environment (Dockerfile dependency commands were verified directly in fresh Python 3.12 / Node 22 environments and live on Render/Vercel).
- **Deadline Discrepancy:** Participant dashboard displayed 27 Dec 2026 23:59 IST while a public rules page displayed an earlier date; owner should confirm official submission status directly.

---

## AI Usage Log (Mandatory Truthful Disclosure)

| Date | AI Tool | Work Assisted | Human Verification / Correction | Evidence |
|---|---|---|---|---|
| 26 Dec 2026 | ChatGPT | Initial competition analysis, architecture planning, handoff specs, dataset audit | Spec reviewed & accepted by participant | `specs/` |
| 26 Dec 2026 | Claude | Scope discipline & three binding safety rules (no model `place_order`, DB-persisted chat restrictions, truthful AI log) | Safety principles locked by participant | [AGENTS.md](AGENTS.md) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V1.0 & V1.1 (FastAPI, PostgreSQL 16, SafeCart, ConfirmLock, `/mcp`, LangGraph, 6-provider LLM, cache, memory, Next.js 15 UI, 30 Postgres tests, 40/40 live evals). | Tagged `v1.1-baseline` (`6711d34`); participant reviewed & verified | `pytest` (30/30), `evals/results/v1_1/` (40/40) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V2.0 (Optimizer, What-If, Express, Decision Receipts, Idempotency, Compass, Group Dining, Genie Shield 8/8, MCP Apps, PWA, Voice, 100-stress + 12-LLM suites). | Tagged `v2.0-baseline` (`7ab40a8`); participant reviewed & verified | `pytest` (39/39), `evals/results/v2_0/` (40/40) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V3.0 Production Edition (Food Passport, Pareto Negotiator, What-If, Autopilot, Rescue, Trust, Scoped MCP, hardened Group Dining, OTel, CI, backup/restore, 50-VU load test, MCP Apps verifier). | Participant deployed to Vercel & Render | `pytest` (48/48), `evals/results/` (40/40), `load_test_v3.json` |
| 27 Dec 2026 | Antigravity (Google DeepMind) | **V3.0.1 Hardening & Final Release Preparation:** Fixed CI lockfile portability, `/api/ops/metrics` auth, MCP token REST isolation & 422 scope validation, >₹2,000 double-click ConfirmLock bypass, 50-VU QueuePool deadlock, SSE DB pool leak, Food Passport validation, `postcss` npm override (`0` vulns), multi-constraint near-miss/What-If fallback (`40/40` evals), stale V2.0 frontend version labels, GFM Markdown table rendering in `<RichText>`, `search_restaurants` `sort_by` ranking accuracy + `get_menu` rating preservation + unsupported included-side/ingredient grounding, and updated README/ARCHITECTURE with live URLs, Render cold-start caveats & honest MCP Apps GUI limitations. | Participant deployed live to Vercel (`twiggy-genie-ten-nu.vercel.app`) & Render (`twiggy-genie-jh1y.onrender.com`), verified public demo auth/recommendations/cart/checkout/tracking & live remote MCP smoke checks; final code review & manual competition submission remain with participant | `pytest` (56/56), `stress_deterministic_100.json` (100/100), `eval_results.json` (40/40), `load_test_v3.json` (765 reqs, 0 dup/err), `mcp_apps_verification_v3.json` (6/6 remote HTTPS), `npm audit` (0 vulns), green GitHub Actions CI |
| 27 Dec 2026 | Antigravity (Google DeepMind) | **Documentation-Only Verification Sync:** Updated `README.md`, `BUILD_STATUS.md`, `ARCHITECTURE.md`, `CHANGELOG.md`, and `specs/WALKTHROUGH.md` to record owner's live external MCP Inspector v2.21.0 verification while preserving the distinction from untested Claude Desktop / Cursor compatibility. | Owner manually verified Bearer auth, MCP initialization, app discovery, tool execution, and external HTML rendering for all 4 tool-linked Apps in external MCP Inspector v2.21.0 on `https://twiggy-genie-jh1y.onrender.com/mcp` (noting UI currently displays raw structured results inside rendered HTML) | Owner manual MCP Inspector v2.21.0 verification on live HTTPS `/mcp` (4/4 tool-linked Apps); docs-only commit |
