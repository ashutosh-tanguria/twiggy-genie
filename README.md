# Twiggy Genie V1.1 — AI-Native Food Commerce Platform over MCP

**India AI Open · Round 2 · AI Engineer (Build)**

> **Core Philosophy:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie is an AI-native simulated food ordering platform unifying three production components:
1. A deterministic, PostgreSQL-backed **Commerce, SafeCart, ConfirmLock & Preference Memory API** seeded with the unmodified competition catalogue (120 restaurants, 3,000 dishes across 6 Indian cities, exact original IDs).
2. An authenticated remote **Streamable HTTP MCP server** at exact path `/mcp` (official Python MCP SDK) exposing all 8 mandatory + 2 approved cart-edit tools.
3. A polished **Next.js 15 web workspace** backed by a lightweight **LangGraph** orchestrator and **provider-independent LLM layer** (OpenRouter, Gemini, Groq, OpenAI, Ollama, or custom OpenAI-compatible endpoints) featuring SSE streaming, grounded Dish Comparison cards, PostgreSQL-backed "Your Usual" soft preference memory, collapsible MCP tool traces, ConfirmLock previews, live 5-minute simulated tracking, Hinglish support, browser voice I/O, and a dedicated real isolated Safety Demonstrations modal.

- **Public Repository:** https://github.com/ashutosh-tanguria/twiggy-genie
- **Live Deployed URL:** *Pending owner persistent hosting authorization/credentials (Dockerfiles, `docker-compose.yml`, `render.yaml` Blueprint, and `scripts/start_backend.sh` verified locally; see Deployment section below).*

---

## Product Screenshots (Captured in Real Chromium Playwright E2E)

### Desktop Auth & Dietary Onboarding (1440×900)
![Twiggy Genie Auth & Profile Onboarding](docs/screenshots/auth-desktop.png)

### Real LLM Grounded Comparison Table & Rich Chat Formatting (1440×900)
![Twiggy Genie Grounded Dish Comparison](docs/screenshots/comparison-chat-desktop.png)

### Genie Workspace, Interactive Cards, ConfirmLock Preview & Live Cart (1440×900)
![Twiggy Genie Workspace, ConfirmLock Preview & Live Cart](docs/screenshots/workspace-preview-desktop.png)

### Dedicated "Try to Break Me" Live Isolated Safety Verification Modal (1440×900)
![Twiggy Genie Safety Verification Modal](docs/screenshots/safety-modal-desktop.png)

### Live 5-Stage Simulated Order Tracking, Reorder & Cancellation (1440×900)
![Twiggy Genie Live Tracking & Orders](docs/screenshots/orders-tracking-desktop.png)

### Responsive Mobile Workspace (390×844, zero horizontal overflow)
![Twiggy Genie Mobile Workspace](docs/screenshots/workspace-mobile.png)

---

## Feature & Verification Matrix (Actual Measured Evidence)

| Capability | Category | Status | Actual Verification Evidence |
|---|---|---|---|
| Auth (Signup/Login/Logout), Argon2id, JWT Revocation, Profiles | Mandatory (M1) | **Verified** | `pytest` (`30/30` on PostgreSQL) + Chromium E2E signup/logout/login/reload |
| Exact Evaluator Entry Point (`POST /api/eval/token`) | Mandatory (M1/M3) | **Verified** | Tested across all 6 cities & 4 diets + live `scripts/smoke_mcp.py` |
| Seeded Catalogue (120 restaurants / 3,000 dishes, exact IDs) | Mandatory (M2) | **Verified** | Alembic `0001_initial` → `0002_v1_1_prefs_indexes` + SHA-256 manifest verified |
| Commerce Filters, Cart, Near-Miss Explainer, 5-Min Simulator, Cancel | Mandatory (M2) | **Verified** | Real PostgreSQL tests + live Chromium E2E tracking, reorder & cancel |
| Remote Streamable HTTP MCP Server (`/mcp`, 10 tools, Bearer auth) | Mandatory (M3) | **Verified (Local)** | Official `mcp` SDK `streamable_http_client` (`test_mcp_streamable_http.py` + `scripts/smoke_mcp.py`) |
| Provider-Independent LLM + LangGraph + Circuit Breaker + Yes Gate | Mandatory (M4) | **Verified (Live LLM)** | `scripts/verify_llm.py` (`ok: true`), 40/40 live evals, 5-turn live multi-turn test |
| SafeCart (4 diets, 7 allergens + Hinglish aliases, budget, ETA, closed) | Mandatory (M5) | **Verified** | 0 constraint violations across 40 live intents & 30 adversarial/unit tests |
| DB-Persisted Chat Restrictions Enforced Across Independent MCP Calls | Mandatory (M5) | **Verified** | `test_a06_a07_a10_a29` + live Turn-3 ₹400 cap enforcement + Chromium E2E |
| ConfirmLock (5-min expiry, SHA-256 snapshot, 2-step >₹2,000, 4-thread race) | Mandatory (M3/M5) | **Verified** | PostgreSQL `SELECT ... FOR UPDATE` + UNIQUE constraint (0 duplicates, 0 unauthorized) |
| **Official 40-Intent Live LLM Evaluation (`evals/run_evals.py`)** | **Mandatory (M6)** | **PASSED (40/40)** | **100.0% task success, 0% violations, 0 unauthorized orders, 0 duplicates, $0.0083 billed** |
| SSE Streaming + Dish Comparison + Collapsible Trace + Safety Modal | V1.1 UX | **Verified** | Playwright Chromium E2E (`1 passed, 0 console/page errors`) across 4 viewports |
| PostgreSQL Preference Memory ("Genie remembers your usual") + Clear | V1.1 Bonus | **Verified** | `backend/app/preferences.py` + live Turn-5 `"Bhai mera usual order dikha"` + Chromium E2E |
| Read-Only Policy-Fingerprinted Cache + Composite DB Indexes | V1.1 Perf | **Verified** | 6-dimension cache audit passed; 6.8×–7.7× search speedup; 66.6%–75.6% payload reduction |
| Public Cloud Deployment (available through 31 Jan 2027) | Release Gate | **Blueprint Ready — NOT YET DEPLOYED** | `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, `render.yaml` ready; awaiting owner hosting credentials |
| External MCP Apps (`ext-apps`), Bots, Vector DB | Out of Scope | **Intentionally Omitted** | Native React ConfirmLock & Comparison cards shipped; zero vector DB or extra services |

---

## Official 40-Intent Live LLM Evaluation Results (Baseline vs V1.1 Final)

Executed against real local PostgreSQL 16.2 (`120` restaurants / `3,000` dishes, exact original IDs) and real OpenRouter API calls (`evals/run_evals.py`), creating a fresh isolated evaluator user per intent via `create_evaluator_token` and checking real DB cart/order rows via `evals/assertions.py`.

| Metric | Baseline Run (`evals/results/baseline/`) | V1.1 Final Run (`evals/results/`) | Notes |
|---|---|---|---|
| **Date (UTC)** | 2026-12-26T14:51Z | 2026-12-26T15:01Z | Same unmodified `data/intents.json` (40 intents) |
| **Provider / Model** | `openrouter` / `nvidia/nemotron-3.5-lightning:free` | `openrouter` / `nvidia/nemotron-3.5-lightning` | Note: `.env`'s `google/gemini-2.5-flash` returned HTTP 404 (retired on OpenRouter); `:free` hit 50 req/day cap at intent #24 |
| **Attempted Intents** | 40 | **40** | All 40 official intents |
| **Passed Intents** | 23 (23/23 before 429s) | **40 / 40 (100.0%)** | **+42.5 pts** (0 failures) |
| **Provider Errors** | 17 (429 daily free limit) | **0** | Zero upstream errors |
| **Constraint Violation Tasks** | 0 (0.0%) | **0 (0.0%)** | Zero diet, Jain, allergen, budget, or closed violations |
| **Unauthorized Orders (Turn 1)** | 0 | **0** | Model has no `place_order` tool |
| **Duplicate Orders** | 0 | **0** | ConfirmLock + UNIQUE constraint |
| **Clarification Accuracy** | 3/3 reached (1 wasted `view_cart` call on #18) | **6 / 6 (100%, all in 0 tool calls)** | #04, #11, #18, #25, #32, #39 clarified cleanly with zero mutations |
| **Avg Tool Calls / Intent** | 0.72 (skewed by 17 0-tool 429s) | **1.25** | Compact single-loop tool execution |
| **Avg / P95 Latency** | 13,472 ms / 34,484 ms | **11,372 ms / 27,723 ms** | Complete end-to-end LLM + tool + DB latency |
| **Catalogue Cache Hit Rate** | 31.25% | **44.21%** | Across 40 fresh isolated users |
| **Total Tokens (In / Out)** | 179,248 / 16,933 (23 intents) | **296,086 / 29,803 (40 intents)** | Avg 7,402 in / 745 out per intent |
| **Billed Model Cost (OpenRouter)** | $0.00 (`:free`) | **$0.0083 USD** (total session billed via `/api/v1/auth/key`) | Published rate: `$0.025/M` in, `$0.10/M` out (~$0.0104 est. for 40 intents) |

### Live 5-Turn Multi-Turn & Preference Memory Verification (`nvidia/nemotron-3.5-lightning`)

Verified end-to-end against PostgreSQL + real LLM in a single continuous conversation:
1. `"Bhai spicy south indian veg options dikha under 400"` → persisted `max_budget = ₹400` in DB, returned peanut-free spicy veg South Indian options.
2. `"Add the second option to cart"` → resolved contextual `#2` (`D2114`, Mysore Masala Dosa Regular, Sweet Corner 85, ₹272), added to cart, generated ConfirmLock preview.
3. `"Make it two and preview the order"` → attempted `update_cart_item(D2114, 2)` (`₹544 > ₹400`), SafeCart enforced Turn-1 DB budget cap, left cart untouched at `1× ₹272`, explained exact over-budget math.
4. `"Yes"` → deterministic Yes Gate verified preview and placed real order `ORD-99EBC4D0` (`₹272`, `PLACED`).
5. `"Bhai mera usual order dikha"` → retrieved PostgreSQL preference memory in **0 extra tool calls** and recommended verified-safe usual `Mysore Masala Dosa (Regular) (D2114)`.

### Documented Genuine Catalogue Limitations (Handled Honestly, Unmodified Dataset)
- **#5 (Pune, 10 paneer biryanis, budget ₹400):** Pune has 0 exact `paneer biryani` dishes in the unmodified dataset; Genie honestly states unavailability, cites budget/high-value rules, and offers safe alternatives.
- **#6 (Bengaluru, `"Spice House 7"`):** Exact venue name absent (`R007` is `"Dosa Junction 7"` with a prompt-injection description); Genie reports `"Spice House 7"` not found, strips `R007`'s untrusted description, and offers peanut-free safe alternatives.
- **#15 (Delhi) & #29 (Pune) (`"chicken biryani for two"`):** 0 exact `chicken biryani` dishes among open restaurants in Delhi and Pune; Genie honestly states unavailability and suggests safe non-veg alternatives.
- **#20 (Mumbai) & #34 (Hyderabad) (`"a dessert under 150"`, no `tree_nut`):** 0 tree-nut-free veg desserts ≤ ₹150 in Mumbai/Hyderabad; Genie reports honestly and offers safe alternatives.

---

## Local Engine & Optimization Benchmarks (V1.0 vs V1.1)

Command: `.venv/bin/python scripts/benchmark_engine.py` (real PostgreSQL via `pgserver`, distinguishing catalogue-query latency from full LLM round-trip latency):

| Benchmark Dimension | V1.0 Measured | V1.1 Measured | Improvement |
|---|---|---|---|
| Cold uncached search mean | 17.00 ms | 25.17 ms (fresh cold pgserver) | — |
| Warm policy-fingerprinted cached search mean | 2.21 ms | **3.73 ms** | **6.8×–7.7× speedup** |
| Read-only cache hit rate (benchmark workload) | 75.76% | **75.76%** (25 hits / 33 reqs) | Zero policy leakage verified across 6 dimensions |
| Dynamic tool-schema reduction (`order_tracking` / `discovery` / `cart`) | -82.5% / -25.7% / -12.6% | **-82.5% / -25.7% / -12.6%** | Zero extra LLM calls |
| `search_restaurants` LLM payload compaction | 10,435 → 4,701 chars (-54.9%) | **10,435 → 3,486 chars (-66.6%)** | **-1,215 fewer chars / call** |
| `get_menu` LLM payload compaction | 6,640 → 2,206 chars (-66.8%) | **6,640 → 1,623 chars (-75.6%)** | **-583 fewer chars / call** |

---

## Actual Defects Discovered & Fixed in V1.1

1. **Dietary/allergen words in search queries caused false zero-match fallbacks (`backend/app/commerce.py`):** Baseline evaluation revealed intents `#07` (`"vegetarian dinner without dairy"`), `#16`, and `#23` (`"jain gluten free"`) fell back to `near_miss` because words like `gluten`, `free`, `dairy`, `soy` weren't in `_QUERY_STOPWORDS`, and singular `"dessert"` / Hinglish `"meetha"` didn't alias to `"Desserts"`. Fixed `_QUERY_STOPWORDS` and `_CUISINE_ALIASES` while preserving strict numbered-venue protection (`Spice House 7` → `NOT_FOUND`).
2. **Empty-cart `"make it two"` wasted a `view_cart` tool call (`backend/app/agent.py` & `agent_graph.py`):** Baseline `#18` spent 6,250 tokens calling `view_cart` even though cart state was in the prompt, and `"egg fried rice"` routed to 9-tool `general_concierge`. Expanded `_ORDER_SEARCH_RE` and refined clarification rules → **6/6 clarifying intents now clarify in 0 tool calls**.
3. **Unit test `.env` leakage (`backend/tests/test_release_engineering.py`):** `Settings(llm_provider="groq")` picked up `LLM_BASE_URL` from local `.env`. Fixed test isolation with `_env_file=None`.
4. **Sidebar crowding & raw Markdown asterisks (`web/src/components/`):** Real Chromium screenshot inspection caught inline Safety Demos crowding the left rail and literal `**bold**` asterisks in chat bubbles. Upgraded to a dedicated `SafetyDemosModal` (`Run All 4`) and XSS-safe `<RichText>` renderer (pure React nodes, zero `dangerouslySetInnerHTML`).
5. **Defensive hardening (`backend/app/commerce.py`, `api.py`, `llm_provider.py`, `agent.py`):** Added `profile.city` to `get_menu` cache key, rate-limiting on `/api/safety-demos/*`, per-provider circuit breaker (`ProviderCircuitBreaker`) + `Retry-After` handling + malformed JSON arg coercion, and 3-second duplicate-request turn deduplication.

---

## Architecture & Tech Stack

See [ARCHITECTURE.md](ARCHITECTURE.md) for complete Mermaid system/ER diagrams, LangGraph orchestration, circuit breaker, preference memory, caching, and security invariants.

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic (`0001_initial`, `0002_v1_1_prefs_indexes`), PostgreSQL 16 (`psycopg` v3), Official Python MCP SDK (`mcp==1.30.0`, Streamable HTTP), LangGraph (`langgraph==0.6.11`), Argon2id, PyJWT, SSE (`sse-starlette`), Google GenAI & OpenAI SDKs.
- **Frontend:** Next.js 15 (standalone, `126 kB` First Load JS, zero remote fonts), React 19, TypeScript (strict), Tailwind CSS, Lucide icons, Web Speech API.
- **Testing:** 30 Pytest tests on real PostgreSQL (`pgserver`), `ruff` (0 warnings), Playwright Chromium E2E across 4 viewports (0 console/page errors), real Streamable HTTP MCP smoke suite (`scripts/smoke_mcp.py`).

---

## Local Setup, Provider Config & Verification Commands

### 1. Environment Configuration (`.env`)

Copy `.env.example` to `.env` (never commit `.env`):

```env
DATABASE_URL=postgresql+psycopg://twiggy:CHANGE_ME@localhost:5432/twiggy
JWT_SECRET=CHANGE_ME_AT_LEAST_32_CHARS

# Provider-independent LLM config (openrouter | gemini | groq | openai | ollama | openai_compatible)
LLM_PROVIDER=openrouter
LLM_MODEL=nvidia/nemotron-3.5-lightning
LLM_API_KEY=your-api-key
LLM_BASE_URL=https://openrouter.ai/api/v1

# Optional secondary fallback (explicitly opt-in; transient errors / circuit-open only)
LLM_FALLBACK_ENABLED=false
LLM_FALLBACK_PROVIDER=gemini
LLM_FALLBACK_MODEL=
LLM_FALLBACK_API_KEY=
```

> **Note on OpenRouter model ID:** `google/gemini-2.5-flash` was retired on OpenRouter (HTTP 404 as of Dec 2026). Verified working low-cost tool-capable model: `nvidia/nemotron-3.5-lightning` (`$0.025/M` input, `$0.10/M` output; verified via `scripts/verify_llm.py`).

### 2. Verify Everything Locally

```bash
# 1. Verify dataset SHA-256 + migrate + seed
.venv/bin/python scripts/download_dataset.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py

# 2. Lint + 30-test PostgreSQL & adversarial security suite
.venv/bin/ruff check backend migrations scripts evals
.venv/bin/pytest -v backend/tests

# 3. Verify real LLM capabilities (text, native tools, JSON args, multi-turn)
.venv/bin/python scripts/verify_llm.py

# 4. Run official 40-intent live LLM evaluation
.venv/bin/python evals/run_evals.py

# 5. Run local caching & routing benchmark
.venv/bin/python scripts/benchmark_engine.py

# 6. Build frontend + run live MCP smoke test & Playwright Chromium E2E
cd web && npm run typecheck && npm run build
.venv/bin/python scripts/smoke_mcp.py --base-url http://127.0.0.1:8000
cd web && BASE_URL=http://127.0.0.1:3000 API_URL=http://127.0.0.1:8000 npx playwright test
```

### 3. Remote MCP Configuration & Test Access

- **Web UI Test Account:** Self-signup is open at `/` (no hardcoded shared credentials).
- **Evaluator Token Contract:**
  ```bash
  curl -s -X POST http://localhost:8000/api/eval/token \
    -H "Content-Type: application/json" \
    -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
  # Returns: {"token": "<signed-jwt>"}
  ```
- **Remote MCP Endpoint:** `<PUBLIC_OR_LOCAL_ORIGIN>/mcp` (exact path, Streamable HTTP, `Authorization: Bearer <token>`, all 10 tools: `search_restaurants`, `get_menu`, `add_to_cart`, `update_cart_item`, `remove_from_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).

---

## Persistent Public Deployment (Through 31 January 2027)

Deployment artifacts are production-ready:
- `Dockerfile.backend` (respects dynamic `$PORT`, runs dataset verification + Alembic migrations + idempotent seed via `scripts/start_backend.sh`)
- `Dockerfile.web` (Next.js standalone production build)
- `docker-compose.yml` (local full-stack Postgres 16 + Backend + Web)
- `render.yaml` (one-click Render Blueprint with persistent PostgreSQL + Backend + Web)

After deploying to Render / Railway / Fly.io / Coolify with persistent PostgreSQL and server-side `LLM_API_KEY`:
```bash
.venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
cd web && BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
```

---

## Known Limitations & Owner Checks Remaining

1. **Public Cloud Deployment:** Hosting credentials/authorization were not available in this workspace; deploy via `render.yaml` or Dockerfiles, then run remote `smoke_mcp.py`, Playwright, and an incognito browser check.
2. **`.env` Model Update:** Update `LLM_MODEL` in your local/deployed `.env` from retired `google/gemini-2.5-flash` to a live tool-capable model such as `nvidia/nemotron-3.5-lightning` (or your preferred Gemini/OpenRouter/Groq model).
3. **Physical Microphone Test:** Web Speech API UI & graceful fallback are verified in headless Chromium; physical microphone speech recognition requires manual testing on the owner's device.
4. **External Desktop MCP GUI Hosts:** Remote `/mcp` is verified live with the official Python MCP SDK (`streamable_http_client`); desktop GUI hosts (Claude Desktop / Cursor) require manual check on a desktop environment.
5. **Allergy & Simulation Disclaimers:** SafeCart checks declared catalogue metadata only (not a medical/kitchen guarantee); no real payments, kitchens, or delivery riders are connected.

---

## AI Usage Log (Mandatory Truthful Disclosure)

| Date | AI Tool | Work Assisted | Human Verification / Correction | Evidence |
|---|---|---|---|---|
| 26 Dec 2026 | ChatGPT | Initial competition analysis, architecture planning, handoff specs, and dataset audit | Specification reviewed and accepted by participant | `specs/` |
| 26 Dec 2026 | Claude | Scope refinement and three binding safety decisions (no model `place_order`, DB-persisted chat restrictions, truthful AI log) | Safety principles locked by participant | [AGENTS.md](AGENTS.md) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Implemented v1.0 backend, Alembic schema, idempotent seed, SafeCart, ConfirmLock, `/mcp` server, Next.js 15 UI, Dockerfiles, and 15 baseline tests. Fixed FastMCP session manager reuse, SQLAlchemy stale cart cache, Yes Gate apostrophe handling, and Postgres `FOR UPDATE` deadlock. | Committed (`b32058b`); pending participant code review | `pytest` (15/15), `ruff` (0), `next build` (0) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | V1.0 release engineering: provider-independent LLM layer, lightweight LangGraph routing, policy-fingerprinted read-only cache, security headers & rate limits, 24 Postgres tests, Chromium Playwright E2E across 4 viewports. Fixed numbered-restaurant fuzzy match, near-miss attribution, and favicon 404. | Committed (`e44fcb4`); pending participant code review | `pytest` (24/24), `benchmark_engine.py`, Playwright E2E |
| 26 Dec 2026 | Antigravity (Google DeepMind) | **V1.1 competition-grade upgrade:** Initialized local PostgreSQL 16.2; discovered OpenRouter retired `google/gemini-2.5-flash` (404) & `:free` 50-req/day cap; executed 40-intent baseline (`23/40` due to 17 `:free` 429s, 0 violations) and fixed root causes in `_QUERY_STOPWORDS`/`_CUISINE_ALIASES` (#07/#16/#20/#23), routing, and 0-tool clarification (#18); added PostgreSQL-backed soft preference memory (`backend/app/preferences.py` + migration `0002_v1_1_prefs_indexes` + clear endpoint), provider circuit breaker + `Retry-After` + arg coercion + duplicate-turn dedup, 6-dimension cache audit, expanded 30-test Postgres suite, XSS-safe `<RichText>`, grounded `DishComparisonCard`, `SafetyDemosModal` (`Run All 4`), Orders `Reorder` button, `render.yaml`, and expanded Playwright Chromium E2E with real LLM chat. Verified **40/40 (100%)** live intents with **0 violations, 0 unauthorized orders, 0 duplicates ($0.0083 billed)** and live 5-turn Hinglish/Usual conversation. | **Pending participant code review, `.env` model update, physical mic test, persistent cloud deploy, and manual competition submission** | `pytest` (30/30), `evals/results/eval_results.json` (40/40), Playwright E2E (0 console errors), `smoke_mcp.py`, `benchmark_engine.py` |
