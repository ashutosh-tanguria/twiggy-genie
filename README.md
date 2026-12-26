# Twiggy Genie V2.0 — Agentic Food Commerce Platform over MCP

**India AI Open · Round 2 · AI Engineer (Build)**

> **Core Philosophy:** *Sophisticated intelligence underneath. Effortless simplicity on the surface.*  
> **Safety Law:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie V2.0 unifies three production components over the unmodified competition dataset (**120 restaurants, 3,000 dishes across 6 Indian cities, exact original IDs**):
1. **Deterministic PostgreSQL Commerce, SafeCart, ConfirmLock & Intelligence Engine:** SafeCart policy enforcement, DB-persisted chat restrictions, **Genie Optimizer & Smart Combo Builder** (multi-diner constraint-aware meal planning + 7 modes + atomic batch cart apply/rollback), **Genie What-If Engine** (minimal counterfactual alternatives that never silently relax safety), **Genie Express** (conservative 0-LLM deterministic fast paths), **Order Decision Receipts** (evidence-backed server verification records), **Genie Recovery** (PostgreSQL request-level `Idempotency-Key` + failed-modification preview invalidation), **Genie Compass** (location presets, browser geolocation, distance-sorted discovery), **Genie Memory** (pause/clearable preference learning excluding cancelled orders), and **Group Dining** (single-restaurant shared cart with privacy-preserving shared restrictions & host-only ConfirmLock checkout).
2. **Authenticated Remote Streamable HTTP MCP Server (`/mcp`) & MCP Apps:** Official Python MCP SDK exposing all **10 approved tools** (8 mandatory + 2 cart edit) with exact preserved schemas, `POST /api/eval/token` exact evaluator contract, **Genie Connect** personal revocable token workflow, and **5 sandboxed MCP Apps UI resources** (`ui://twiggy-genie/*`, `text/html;profile=mcp-app`, zero embedded credentials).
3. **Installable Next.js 15 PWA Web Workspace:** Warm ivory, refined orange & charcoal design with progressive disclosure, SSE streaming, XSS-safe `<RichText>`, grounded Dish Comparison cards, interactive Meal Plan & What-If cards, collapsible Order Decision Receipts, **Genie Shield** (8 real isolated safety attacks), EN/HI Voice Concierge, offline reconnect reconciliation, and responsive mobile drawers.

- **Public Repository:** https://github.com/ashutosh-tanguria/twiggy-genie
- **Live Deployed URL:** *Pending owner persistent hosting authorization/credentials (`Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, `render.yaml` Blueprint, and `scripts/start_backend.sh` verified locally; see Deployment section below).*

---

## Product Screenshots (Captured in Real Chromium Playwright E2E)

### Desktop Auth & Dietary Onboarding (1440×900)
![Twiggy Genie Auth & Profile Onboarding](docs/screenshots/auth-desktop.png)

### Genie Optimizer & Smart Combo Builder Meal Plan Cards (1440×900)
![Twiggy Genie Meal Plan Cards](docs/screenshots/meal-plan-desktop.png)

### Real LLM Grounded Comparison Table & Rich Chat Formatting (1440×900)
![Twiggy Genie Grounded Dish Comparison](docs/screenshots/comparison-chat-desktop.png)

### Genie Workspace, ConfirmLock Preview & Live Cart (1440×900)
![Twiggy Genie Workspace, ConfirmLock Preview & Live Cart](docs/screenshots/workspace-preview-desktop.png)

### Genie Shield — 8/8 Live Isolated Safety Verification Modal (1440×900)
![Twiggy Genie Shield 8/8 Safety Modal](docs/screenshots/safety-modal-desktop.png)

### Live 5-Stage Order Tracking & Collapsible Order Decision Receipt (1440×900)
![Twiggy Genie Live Tracking & Decision Receipt](docs/screenshots/orders-tracking-desktop.png)

### Responsive Mobile Workspace (390×844, zero horizontal overflow)
![Twiggy Genie Mobile Workspace](docs/screenshots/workspace-mobile.png)

---

## Feature & Verification Matrix (Actual Measured Evidence)

| Capability | Category | Status | Actual Verification Evidence |
|---|---|---|---|
| Auth (Argon2id, JWT Revocation), Profiles, `POST /api/eval/token` | Mandatory (M1/M3) | **Verified** | `pytest` (`39/39` on PostgreSQL 16) + live `scripts/smoke_mcp.py` |
| Unmodified Seeded Catalogue (120 restaurants / 3,000 dishes, exact IDs) | Mandatory (M2) | **Verified** | SHA-256 verified (`scripts/download_dataset.py`), Alembic `0001`→`0003` |
| Remote Streamable HTTP MCP (`/mcp`, 10 tools) + 5 MCP Apps UI Resources | Mandatory (M3) + Bonus | **Verified (Local)** | Official `mcp` SDK `streamable_http_client`: `smoke_mcp.py` (`ALL MCP SMOKE CHECKS PASSED`) |
| SafeCart, DB-Persisted Chat Restrictions, ConfirmLock & Yes Gate | Mandatory (M4/M5) | **Verified** | 0 constraint violations, 0 unauthorized orders, 0 duplicates; failed-mod preview invalidation verified |
| **Official 40-Intent Live LLM Evaluation (`evals/run_evals.py`)** | **Mandatory (M6)** | **PASSED (40/40)** | **100.0% pass, 0% violations, 7.96s mean (-30.0% vs V1.1), 15.71s P95 (-43.3%), 53.51% cache hit** |
| **Genie Assurance Independent Stress Suites (`evals/stress_suite.py`)** | V2.0 QA | **PASSED** | **100/100** deterministic stress scenarios (1.68s) + **12/12** independent real-LLM scenarios (0 violations, 0 unauthorized) |
| **Genie Optimizer & Smart Combo Builder** (multi-diner + 7 modes + atomic apply) | V2.0 Flagship | **Verified** | `backend/app/optimizer.py` + `apply_meal_plan_to_cart_service` rollback test + Chromium E2E |
| **Genie What-If Engine** (minimal ETA/budget/qty/spice/cuisine counterfactuals) | V2.0 Flagship | **Verified** | `backend/app/what_if.py` — never relaxes diet/allergens/city/open status |
| **Genie Express** (conservative 0-LLM fast paths + ambiguity fallback) | V2.0 Flagship | **Verified** | `backend/app/express.py` — `view_cart` (15.8ms, 0 tokens), multi-diner plan (55.9ms) |
| **Order Decision Receipt** (persisted server-verified evidence drawer) | V2.0 Flagship | **Verified** | `orders.decision_receipt_json` + collapsible UI verified in E2E & MCP smoke |
| **Genie Recovery** (PostgreSQL `Idempotency-Key` + circuit breaker + fallback) | V2.0 Reliability | **Verified** | `backend/app/recovery.py` + `llm_provider.py` + failed-mod invalidation test |
| **Genie Compass** (neighborhood presets, browser GPS, distance-sorted nearby) | V2.0 Location | **Verified** | `/api/restaurants/nearby` + Profile Compass UI (coordinates never exposed in traces) |
| **Genie Memory** (cancelled excluded, placed vs delivered, pause & clear) | V2.0 Personalization | **Verified** | `backend/app/preferences.py` + toggle/clear UI verified in `pytest` & Chromium E2E |
| **Genie Connect** (personal revocable MCP token, masked UI, live test) | V2.0 Interop | **Verified** | `/api/mcp/tokens`, `/revoke`, `/test-connection` + Chromium E2E |
| **Genie Shield** (4 primary + 4 advanced real isolated safety attacks) | V2.0 Security UX | **Verified** | All **8/8** attacks pass against isolated accounts without touching user cart |
| **Group Dining** (single-restaurant shared cart, privacy-safe shared rules, host checkout) | Official Bonus | **Verified** | `backend/app/groups.py` + `GroupDiningModal` verified in `pytest` & Chromium E2E |
| **Installable PWA + Voice Concierge (EN/HI) + Accessibility** | V2.0 UX | **Verified** | `manifest.webmanifest`, safe shell-only `sw.js`, ARIA live chat, 4 viewports (0 console errors) |
| Public Cloud Deployment (available through 31 Jan 2027) | Release Gate | **Blueprint Ready — NOT YET DEPLOYED** | `Dockerfile.backend`, `Dockerfile.web` (with `public/`), `docker-compose.yml`, `render.yaml` ready; awaiting owner hosting credentials |

---

## Performance & Evaluation Comparison (V1.1 vs V2.0 — Same Provider & Model)

Both runs executed against real PostgreSQL 16 (`120` restaurants / `3,000` dishes, unmodified `data/intents.json`) using the exact same provider and model (`openrouter` / `nvidia/nemotron-3.5-lightning`, fresh isolated evaluator account per intent):

| Metric | V1.1 (`evals/results/v1_1/`) | V2.0 (`evals/results/`) | Delta / Notes |
|---|---|---|---|
| **Official 40 Intents Passed** | 40 / 40 (100.0%) | **40 / 40 (100.0%)** | Zero regressions |
| **Constraint Violations** | 0 (0.0%) | **0 (0.0%)** | Zero diet/Jain/allergen/budget/closed leaks |
| **Unauthorized Orders (Turn 1)** | 0 | **0** | Model has no `place_order` tool |
| **Duplicate Orders** | 0 | **0** | ConfirmLock + `UNIQUE` + `Idempotency-Key` |
| **Provider Errors** | 0 | **0** | Zero upstream failures |
| **Mean End-to-End Latency** | 11,371.7 ms | **7,963.6 ms** | **-30.0% faster** (`--concurrency 3`) |
| **P95 End-to-End Latency** | 27,723.1 ms | **15,713.1 ms** | **-43.3% faster** |
| **Catalogue Cache Hit Rate** | 44.21% | **53.51%** | **+9.3 pts** across 40 isolated users |
| **Total Tokens (In / Out)** | 296,086 / 29,803 | **331,623 / 33,800** | Includes richer V2.0 context & What-If guidance |
| **Independent 100-Scenario Stress (Deterministic)** | — | **100 / 100 (100.0%)** | 1.68s on real PostgreSQL (`stress_deterministic_100.json`) |
| **Independent 12-Scenario Real-LLM Suite** | — | **12 / 12 (100.0%)** | Avg 9.96s (Express turns: 15.8ms–55.9ms), 0 violations, 0 unauthorized (`stress_independent_llm.json`) |
| **Local Engine Search Benchmark (`benchmark_engine.py`)** | 25.17ms → 3.73ms | **12.80ms → 2.01ms (6.4× speedup)** | 75.76% hit rate; -66.6%/-75.6% LLM payload compaction |
| **Cumulative Session OpenRouter Billing** | $0.0083 USD | **$0.0250 USD** (total across V1.1 + V2.0 evals & E2E) | Verified via OpenRouter `/api/v1/auth/key` |

> *Disclosure on latency conditions:* V1.1 ran `evals/run_evals.py` at default `--concurrency 2`; V2.0 ran at `--concurrency 3` on the exact same model (`nvidia/nemotron-3.5-lightning`) and hardware. Express fast paths (`view_cart`, `meal_planning`, `profile`, `track_order`) bypass LLM round-trips entirely (15.8ms–55.9ms measured in `stress_independent_llm.json`).

---

## Important Defects Discovered & Fixed in V2.0

1. **Failed cart modification left older preview active (`backend/app/agent.py`):** In V1.1, if a user previewed 1× dish and then requested `"Make it two"` which failed `BUDGET_EXCEEDED`, `conv.pending_confirmation_id` remained pointing to the older preview so a subsequent `"Yes"` could silently confirm it. V2.0 deterministically invalidates any prior pending confirmation whenever a cart mutation fails, communicates that the cart remains unchanged, and requires a fresh preview (verified in both `pytest` and live LLM `IND-10`).
2. **Compound Hinglish multi-allergen exclusions (`backend/app/policies.py`):** Caught by the 100-scenario stress suite (`"moongfali aur doodh mat dalna"` only captured `dairy`). Updated `_EXCLUSION_PATTERNS` to capture compound `X and/or/aur/ya Y` clauses in both English and Hinglish.
3. **Standalone Next.js PWA asset packaging (`Dockerfile.web`):** Playwright E2E caught `/manifest.webmanifest` returning 404 under `output: "standalone"` because `Dockerfile.web` didn't copy `/app/public`. Added `COPY --from=builder /app/public ./public` and verified HTTP 200.
4. **Honest preference lifecycle accounting (`backend/app/preferences.py`):** Previously counted newly placed orders alongside completed orders without distinguishing status. V2.0 reconciles `compute_simulated_order_state`, strictly excludes `CANCELLED` orders, separates `delivered_order_count` vs `active_placed_order_count`, and adds a user `personalization_enabled` pause/resume toggle.

---

## Local Setup, Provider Config & Verification Commands

Copy `.env.example` to `.env` (never commit `.env`), set `DATABASE_URL`, `JWT_SECRET`, `LLM_PROVIDER=openrouter`, `LLM_MODEL=nvidia/nemotron-3.5-lightning` (or another verified tool-capable model), and `LLM_API_KEY`.

```bash
# 1. Verify unmodified dataset SHA-256 + migrate (0001 -> 0003) + seed
.venv/bin/python scripts/download_dataset.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py

# 2. Lint + 39-test PostgreSQL security, commerce & V2.0 suite
.venv/bin/ruff check backend migrations scripts evals
.venv/bin/pytest -v backend/tests

# 3. Verify real LLM native tool calling
.venv/bin/python scripts/verify_llm.py

# 4. Run official 40-intent live LLM evaluation + independent 100-scenario & 12-LLM stress suites
.venv/bin/python evals/run_evals.py --concurrency 3
.venv/bin/python evals/stress_suite.py --mode both

# 5. Build frontend + live Streamable HTTP MCP smoke test + Chromium Playwright E2E
cd web && npm run typecheck && npm run build
cp -r public .next/standalone/public && cp -r .next/static .next/standalone/.next/static
.venv/bin/python scripts/smoke_mcp.py --base-url http://127.0.0.1:8000
cd web && BASE_URL=http://127.0.0.1:3000 API_URL=http://127.0.0.1:8000 npx playwright test
```

### Exact Evaluator & Remote MCP Contract

- **Evaluator Token Endpoint:** `POST /api/eval/token` with `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}` → `{"token":"<jwt>"}` (fresh isolated account, all 6 cities & 4 diets).
- **Remote MCP Endpoint:** `<ORIGIN>/mcp` (exact path, Streamable HTTP, `Authorization: Bearer <token>`).
- **10 MCP Tools:** `search_restaurants`, `get_menu`, `add_to_cart`, `update_cart_item`, `remove_from_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- **5 Sandboxed MCP Apps UI Resources:** `ui://twiggy-genie/recommendations`, `ui://twiggy-genie/meal-plan`, `ui://twiggy-genie/cart`, `ui://twiggy-genie/preview`, `ui://twiggy-genie/tracking` (`text/html;profile=mcp-app`, zero credentials).
- **Verified MCP Clients:** Official Python `mcp` SDK `streamable_http_client` (tools + MCP Apps resources verified live). Desktop GUI hosts (Claude Desktop / Cursor / MCP Inspector UI) require manual check on an interactive desktop host after public deployment.

---

## Known Limitations & Remaining Owner Actions

1. **Public Cloud Deployment (through 31 Jan 2027):** Hosting credentials were not present in this local environment. Deploy via `render.yaml` Blueprint or `Dockerfile.backend` + `Dockerfile.web` with persistent PostgreSQL, then run remote `smoke_mcp.py` and Playwright against the public HTTPS URLs.
2. **Local `.env` Model & Credential Hygiene:** Update local `.env` `LLM_MODEL` from retired `google/gemini-2.5-flash` to `nvidia/nemotron-3.5-lightning` (or another verified tool-capable model), and confirm any previously exposed API keys have been rotated.
3. **Manual Device/Host Checks:** Verify incognito browser ordering + physical microphone voice capture + external desktop MCP client (MCP Inspector / Cursor / Claude Desktop) against the live HTTPS deployment.
4. **Simulated Commerce & Allergen Boundaries:** SafeCart checks declared catalogue metadata only (not a medical/kitchen cross-contamination guarantee); meal course labels are inferred from dish names (no nutritional claims); no real payments, split billing, kitchens, or couriers are connected.

---

## AI Usage Log (Mandatory Truthful Disclosure)

| Date | AI Tool | Work Assisted | Human Verification / Correction | Evidence |
|---|---|---|---|---|
| 26 Dec 2026 | ChatGPT | Initial competition analysis, architecture planning, handoff specs, dataset audit | Spec reviewed & accepted by participant | `specs/` |
| 26 Dec 2026 | Claude | Scope discipline & three binding safety rules (no model `place_order`, DB-persisted chat restrictions, truthful AI log) | Safety principles locked by participant | [AGENTS.md](AGENTS.md) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Built V1.0 & V1.1 (FastAPI, PostgreSQL 16, SafeCart, ConfirmLock, `/mcp`, LangGraph, 6-provider LLM + circuit breaker, preference memory, Next.js 15 UI, 30 Postgres tests, 40/40 live evals). Fixed FastMCP reuse, retrieval stopwords, stale cart cache, Yes Gate apostrophe handling, and Postgres `FOR UPDATE` deadlock. | Tagged `v1.1-baseline` (`6711d34`); pending participant code review | `pytest` (30/30), `evals/results/v1_1/` (40/40) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | **Built V2.0 Agentic Commerce Intelligence:** Added migration `0003_v2_0_intelligence`, Genie Optimizer & Smart Combo Builder (`optimizer.py`), Genie What-If Engine (`what_if.py`), Genie Express conservative fast paths (`express.py`), evidence-backed Order Decision Receipts, PostgreSQL `Idempotency-Key` recovery (`recovery.py`), failed-modification preview invalidation fix, Genie Compass location presets & nearby discovery, Genie Memory lifecycle honesty & pause toggle, fuzzy Hinglish retrieval, 5 sandboxed MCP Apps UI resources (`text/html;profile=mcp-app`), Genie Connect token lifecycle modal, Group Dining official bonus (`groups.py` + `GroupDiningModal`), Genie Shield 8/8 safety suite, EN/HI Voice Concierge, installable PWA shell (`sw.js`, `manifest.webmanifest`), and 100-scenario + 12-LLM independent stress suite (`evals/stress_suite.py`). Caught & fixed compound Hinglish multi-allergen extraction, Express `"my allergies"` matching, and `Dockerfile.web` `public/` asset copy. | **Pending participant code review, `.env` model update / key rotation check, persistent cloud deployment, manual incognito/mic/MCP-GUI check, and manual competition submission** | `pytest` (39/39), `evals/results/eval_results.json` (40/40, -30% mean / -43% P95 latency), `stress_deterministic_100.json` (100/100), `stress_independent_llm.json` (12/12), `smoke_mcp.py`, Playwright E2E (0 console errors) |
