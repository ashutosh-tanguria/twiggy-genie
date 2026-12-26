# Twiggy Genie — AI-Native Food Commerce Platform over MCP

**India AI Open · Round 2 · AI Engineer (Build)**

> **Core Philosophy:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie is an AI-native simulated food ordering platform unifying three production components:
1. A deterministic, PostgreSQL-backed **Commerce & SafeCart API** seeded with the unmodified competition catalogue (120 restaurants, 3,000 dishes across 6 Indian cities, exact original IDs).
2. An authenticated remote **Streamable HTTP MCP server** at exact path `/mcp` (official Python MCP SDK) exposing all 8 mandatory + 2 approved cart-edit tools.
3. A **Next.js web workspace** backed by a lightweight **LangGraph** orchestrator and **provider-independent LLM layer** (Gemini, OpenRouter, Groq, OpenAI, Ollama, or any custom OpenAI-compatible endpoint), with SSE streaming, collapsible tool traces, ConfirmLock previews, live 5-minute simulated tracking, Hinglish support, browser voice input/output, and real isolated safety demonstrations.

- **Public Repository:** https://github.com/ashutosh-tanguria/twiggy-genie
- **Live Deployed URL:** *Pending owner persistent hosting credentials & deployment authorization (Docker & startup scripts verified locally; see Deployment section below).*

---

## Product Screenshots (Captured in Real Chromium Playwright E2E)

### Desktop Auth & Dietary Onboarding (1440×900)
![Twiggy Genie Auth & Profile Onboarding](docs/screenshots/auth-desktop.png)

### Desktop Genie Workspace, ConfirmLock Preview Card, Live Cart & Real Safety Demos (1440×900)
![Twiggy Genie Workspace, ConfirmLock Preview, Live Cart & Isolated Safety Demos](docs/screenshots/workspace-preview-desktop.png)

### Live 5-Stage Simulated Order Tracking & Pre-PREPARING Cancellation (1440×900)
![Twiggy Genie Live Tracking & Orders](docs/screenshots/orders-tracking-desktop.png)

### Responsive Mobile Workspace (390×844, zero horizontal overflow)
![Twiggy Genie Mobile Workspace](docs/screenshots/workspace-mobile.png)

---

## Feature & Verification Status (Honest Matrix)

| Capability | Category | Status | Actual Verification Evidence |
|---|---|---|---|
| Auth (Signup/Login/Logout), Argon2id, JWT Revocation, Profiles | Mandatory (M1) | **Verified** | `pytest` (`test_a01`, `test_a02_a16`) + Chromium E2E signup/logout/login/reload |
| Exact Evaluator Entry Point (`POST /api/eval/token`) | Mandatory (M1/M3) | **Verified** | Tested across all 6 cities & 4 diets + live `scripts/smoke_mcp.py` |
| Seeded Catalogue (120 restaurants / 3,000 dishes, exact IDs) | Mandatory (M2) | **Verified** | Alembic `0001_initial` + idempotent `scripts/seed.py` + SHA-256 manifest verified |
| Commerce Filters, Cart, Near-Miss Explainer, 5-Min Simulator, Cancel | Mandatory (M2) | **Verified** | `pytest` on PostgreSQL (`pgserver`) + Chromium E2E live tracking & cancellation |
| Remote Streamable HTTP MCP Server (`/mcp`, 10 tools, Bearer auth) | Mandatory (M3) | **Verified (Local)** | Official `mcp` SDK `streamable_http_client` (`test_real_mcp_streamable_http_end_to_end` + `scripts/smoke_mcp.py`) |
| Provider-Independent LLM + LangGraph Orchestrator + Yes Gate | Mandatory (M4) | **Verified (Unit/Engine)** | `test_agent_yes_gate.py` + `test_release_engineering.py`; live cloud LLM run pending owner API key |
| SafeCart (4 diets, 7 allergens + Hinglish aliases, budget, ETA, closed rule) | Mandatory (M5) | **Verified** | `test_adversarial_and_commerce.py` + `test_release_engineering.py` (exact ₹2,000 vs ₹2,001 boundary, 8 injected restaurants) |
| DB-Persisted Chat Restrictions Enforced Across Independent MCP Calls | Mandatory (M5) | **Verified** | `test_a06_a07_a10_a29_persisted_chat_restrictions_enforced_by_mcp` + Chromium E2E |
| ConfirmLock (5-min expiry, SHA-256 snapshot, 2-step >₹2,000, 4-thread race = 1 order) | Mandatory (M3/M5) | **Verified** | PostgreSQL `SELECT ... FOR UPDATE` + UNIQUE constraint tested in `test_a13..a24` & Chromium E2E |
| Official 40-Intent Live LLM Evaluation Run (`evals/run_evals.py`) | Mandatory (M6) | **Harness Ready — NOT YET RUN** | Requires owner's real `LLM_API_KEY` / `LLM_MODEL` in `.env` (mocked runs are never claimed as E2E) |
| SSE Streaming + Collapsible Tool Trace + Live Tracking in Chat | Good-to-Have (G1/G3) | **Verified** | Centralized single-stream SSE + route badge + retry banner verified in Chromium E2E |
| Hinglish, Browser Voice UI, 4 Real Isolated Safety Demos | Bonus | **Verified (Voice UI only)** | Hinglish extraction tested in pytest/Chromium; physical microphone capture requires owner manual test |
| Read-Only Policy-Fingerprinted Catalogue Cache + Dynamic Tool Routing | Performance | **Verified** | `scripts/benchmark_engine.py`: 7.7× search speedup (17.0ms → 2.21ms), 75.76% cache hit rate, 12.6–82.5% tool schema reduction |
| Public Cloud Deployment (up through 31 Jan 2027) | Release Gate | **Docker Ready — NOT YET DEPLOYED** | Pending owner persistent hosting credentials & authorization |
| External MCP Apps (`ext-apps`), Bots, Vector DB, Preference Memory | Out of Scope | **Intentionally Omitted** | Native React ConfirmLock cards shipped; scope kept focused and auditable |

---

## Technology Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL (`psycopg` v3), Official Python MCP SDK (`mcp==1.30.0`, Streamable HTTP), LangGraph (`langgraph==0.6.11`), Argon2id (`argon2-cffi`), PyJWT, SSE (`sse-starlette`), Google GenAI (`google-genai`) & OpenAI (`openai`) SDKs.
- **Frontend:** Next.js 15 (standalone output), React 19, TypeScript (strict), Tailwind CSS, Lucide icons, Web Speech API (optional browser voice). Zero external remote font dependencies.
- **Testing & Quality:** Pytest, `pytest-asyncio`, `pgserver` (real embedded PostgreSQL), `ruff`, Playwright Chromium E2E (`@playwright/test`).
- **Deployment:** Multi-stage `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, and reproducible `scripts/download_dataset.py` + `scripts/start_backend.sh`.

---

## Architecture Summary

See [ARCHITECTURE.md](ARCHITECTURE.md) for the complete architecture, Mermaid diagrams, relational schema, and trade-offs.

Key invariants:
- **Single deterministic policy core:** Both REST (`/api/*`) and Remote MCP (`/mcp`) call the exact same service layer in `backend/app/commerce.py` and `backend/app/policies.py`.
- **Model never places orders:** `place_order` and `acknowledge_high_value` are excluded from `GENIE_ALLOWED_TOOL_NAMES` (both schema and runtime execution). Inside Genie, only deterministic server code (`approve_confirmation_action`) places orders after real user confirmation.
- **DB-persisted chat restrictions:** Dietary, allergen, budget, and ETA limits extracted deterministically from trusted user chat messages persist in PostgreSQL before any tool runs, so external MCP clients enforce them immediately.
- **Zero-extra-LLM LangGraph orchestration:** Deterministic capability routing selects a minimal safe subset of tools per turn, executes independent read tools in parallel, runs state mutations strictly sequentially, reconciles cart/order state on mid-turn fallback, and self-verifies responses against real DB outputs.
- **Read-only catalogue caching:** Policy-fingerprinted TTL+LRU cache accelerates catalogue lookups without ever caching auth tokens, carts, confirmations, or safety decisions.

---

## Local Setup & Environment Configuration

### 1. Configure `.env`

Copy `.env.example` to `.env` (never commit `.env`):

```bash
cp .env.example .env
```

#### Provider-Independent LLM Configuration

Switch providers purely through environment variables — no code changes required:

```env
# Option A: OpenRouter (OpenAI-compatible)
LLM_PROVIDER=openrouter
LLM_MODEL=your-selected-tool-capable-model-id
LLM_API_KEY=your-openrouter-key
LLM_BASE_URL=https://openrouter.ai/api/v1

# Option B: Google Gemini (native google-genai SDK)
# LLM_PROVIDER=gemini
# LLM_MODEL=gemini-2.5-flash
# LLM_API_KEY=your-gemini-key
# LLM_BASE_URL=

# Option C: Groq (OpenAI-compatible)
# LLM_PROVIDER=groq
# LLM_MODEL=your-tool-capable-groq-model
# LLM_API_KEY=your-groq-key
# LLM_BASE_URL=https://api.groq.com/openai/v1

# Option D: OpenAI
# LLM_PROVIDER=openai
# LLM_MODEL=your-tool-capable-openai-model
# LLM_API_KEY=your-openai-key
# LLM_BASE_URL=https://api.openai.com/v1

# Option E: Ollama (local dev, no cloud API key needed)
# LLM_PROVIDER=ollama
# LLM_MODEL=your-local-tool-capable-model
# LLM_API_KEY=
# LLM_BASE_URL=http://localhost:11434/v1

# Shared bounds
LLM_TEMPERATURE=0.2
LLM_MAX_TOKENS=2048
LLM_TIMEOUT_SECONDS=60
LLM_MAX_TOOL_ITERATIONS=10
LLM_MAX_RETRIES=2

# Optional Secondary Fallback (explicitly opt-in; transient failures only)
LLM_FALLBACK_ENABLED=false
LLM_FALLBACK_PROVIDER=gemini
LLM_FALLBACK_MODEL=
LLM_FALLBACK_API_KEY=
LLM_FALLBACK_BASE_URL=
```

Validate your configured LLM provider & native tool-calling compatibility before running evaluations:

```bash
.venv/bin/python scripts/verify_llm.py --check-fallback
```

### 2. Run with Docker Compose (Recommended)

```bash
docker compose up --build
```

`scripts/start_backend.sh` automatically verifies/fetches the official competition dataset (`scripts/download_dataset.py`), runs Alembic migrations (`alembic upgrade head`), and executes idempotent seeding (`scripts/seed.py`) before starting Uvicorn.

- Web UI: `http://localhost:3000`
- Backend API & Health: `http://localhost:8000/health`
- Remote MCP Server: `http://localhost:8000/mcp`

### 3. Run Locally Without Docker

```bash
# Backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python scripts/download_dataset.py
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000

# Frontend (second terminal)
cd web
npm ci
npm run dev
```

### Test Accounts / Safe Demo Access

- **Web UI:** Self-signup is open at `/` (create any isolated user with custom city, address, diet, allergens, and budget — no hardcoded shared admin or password).
- **Automated / External MCP:** Mint an isolated user on demand via `POST /api/eval/token`.

---

## Remote MCP Server & Evaluator Contract

### Exact Evaluator Token Endpoint

```bash
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response:
```json
{"token": "<signed-jwt-bearer-token>"}
```

### External MCP Client Configuration (Streamable HTTP)

- **Endpoint:** `<PUBLIC_OR_LOCAL_ORIGIN>/mcp` (exact path, no trailing-slash redirect)
- **Transport:** Streamable HTTP (`POST` / `GET` / `DELETE`)
- **Authentication Header:** `Authorization: Bearer <token>`

Example MCP client JSON configuration (for Streamable HTTP-capable hosts / MCP Inspector):

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "transport": "streamable-http",
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <TOKEN_FROM_POST_API_EVAL_TOKEN>"
      }
    }
  }
}
```

> **Verification honesty note:** Verified live over real HTTP using the official Python MCP SDK (`streamable_http_client`) via `scripts/smoke_mcp.py` and `backend/tests/test_mcp_streamable_http.py`. Desktop GUI hosts (Claude Desktop / Cursor) have not been physically tested on this headless Linux machine.

### Supported MCP Tools (10 Total)

| Tool | Scope | Description |
|---|---|---|
| `search_restaurants` | Mandatory | Safe filtered search in user's city with structured near-miss reasons & safe alternatives |
| `get_menu` | Mandatory | Safe filtered menu for `restaurant_id` (raw descriptions omitted) |
| `add_to_cart` | Mandatory | Server-validated cart add (city, open status, diet, Jain, allergens, budget, ETA, single-restaurant) |
| `view_cart` | Mandatory | Current cart, server total, active profile + persisted chat restrictions, blocked items |
| `preview_order` | Mandatory | Generates 5-min single-use `confirmation_id` bound to immutable SHA-256 snapshot |
| `place_order` | Mandatory (External MCP only) | Atomic order placement, >₹2,000 `acknowledge_high_value` enforcement, idempotent replay |
| `track_order` | Mandatory | Reconciles timestamp-persisted 5-stage simulated order lifecycle |
| `cancel_order` | Mandatory | Cancels order strictly before `PREPARING` |
| `update_cart_item` | Approved cart edit | Update item quantity (`0` removes), revalidates full cart, invalidates stale previews |
| `remove_from_cart` | Approved cart edit | Removes dish from cart and invalidates stale previews |

---

## Test, Benchmark & Evaluation Commands (Actual Results)

### 1. Backend Lint, Unit, Adversarial, PostgreSQL Concurrency & Real MCP Tests

```bash
.venv/bin/ruff check backend migrations scripts evals
.venv/bin/pytest -v backend/tests
```

**Actual Measured Results (26 Dec 2026, real PostgreSQL via `pgserver`):**
- `ruff check`: **0 errors**
- `pytest -v backend/tests`: **24 passed, 0 failed in 3.92s**
  - Unit policy rules (`test_unit_policies.py`): 6/6 passed
  - Adversarial SafeCart, Persisted Chat Restrictions, ConfirmLock, 4-Thread Concurrency, 8 Injected Restaurants, 4 Safety Demos (`test_adversarial_and_commerce.py`): 6/6 passed
  - Genie Yes Gate, High-Value 2-Step & Failure Recovery (`test_agent_yes_gate.py`): 2/2 passed
  - Live HTTP Official MCP SDK Streamable HTTP E2E (`test_mcp_streamable_http.py`): 1/1 passed
  - Release Engineering Suite (`test_release_engineering.py`): 9/9 passed (exact ₹2,000 vs ₹2,001 boundary, all 6 cities & 4 diets, profile/address preview invalidation, forged client price rejection, closed & nonexistent numbered restaurant near-miss, all 6 LLM provider configs & secret redaction, retry & opt-in fallback, read-only cache policy isolation, LangGraph routing/parallel reads/self-verification, security headers)

### 2. Frontend Typecheck, Production Build & Real Chromium Playwright E2E

```bash
cd web && npm run typecheck && npm run build
BASE_URL=http://127.0.0.1:3000 API_URL=http://127.0.0.1:8000 npx playwright test
```

**Actual Measured Results (26 Dec 2026, live PostgreSQL + Uvicorn + Next.js standalone + real Chromium):**
- `tsc --noEmit` + `next build`: **0 errors** (`122 kB` First Load JS, zero external font requests)
- `scripts/smoke_mcp.py`: **ALL MCP SMOKE CHECKS PASSED**
- Playwright Chromium E2E (`web/e2e/twiggy.spec.ts`): **PASSED (0 console errors, 0 uncaught page errors)** across 1440×900, 1024×768, 390×844, and 360×800 viewports (signup, logout/login, profile edit + reload persistence, live cart + qty controls, ConfirmLock preview + stale invalidation, normal order + live tracking + cancel, high-value >₹2,000 two-step confirmation, all 4 isolated safety demos `BLOCKED SAFELY`, MCP modal, provider-error recovery with Retry + cart preservation, mobile bottom-sheet cart, zero horizontal overflow).

### 3. Local Engine & Caching Benchmark (Before vs After)

```bash
.venv/bin/python scripts/benchmark_engine.py
```

**Actual Measured Results on PostgreSQL (`pgserver`):**
- Catalogue search mean latency: **17.00 ms** (cold/uncached) → **2.21 ms** (warm/cached) — **7.7× speedup**
- Overall read-only cache hit rate: **75.76%** (25 hits / 33 requests; auth/carts/confirmations never cached)
- Dynamic LangGraph tool-schema payload reduction: **-82.5%** (`order_tracking`), **-25.7%** (`discovery_recommendation`), **-12.6%** (`cart_management`)
- Tool-result LLM context compaction: **-54.9%** (`search_restaurants`: 10,435 → 4,701 chars), **-66.8%** (`get_menu`: 6,640 → 2,206 chars)

### 4. Official 40-Intent Live LLM Evaluation Harness

Configure your LLM provider in `.env`, verify tool calling (`scripts/verify_llm.py`), then run:

```bash
.venv/bin/python evals/run_evals.py
```

Outputs reproducible `evals/results/eval_results.json` and `evals/results/eval_results.csv` recording provider, model, task success rate, constraint violation count/rate, unauthorized/duplicate order counts, avg tool calls, mean & P95 latency, token counts, and cache hit rate.

**Current Official 40-Intent Status:** `NOT YET RUN` — awaiting owner-configured `.env` credentials (`LLM_API_KEY` / `LLM_MODEL`). Per competition rules, mocked runs are never substituted as end-to-end LLM evaluation evidence.

---

## Safety Guarantees, Simulation Assumptions & Known Limitations

- **Allergy disclaimer:** SafeCart verifies declared catalogue metadata (*"No conflicting declared allergens in the supplied catalogue"*). It is not a medical or kitchen cross-contamination guarantee.
- **External MCP human-consent boundary:** External MCP hosts retain access to `place_order` per the competition contract. Server-side ConfirmLock validates ownership, expiry, SHA-256 snapshot, SafeCart rules, single-use consumption, and `acknowledge_high_value=true` for >₹2,000, but protocol arguments alone cannot cryptographically prove an external host showed a human confirmation prompt.
- **Open hours (`ENFORCE_OPEN_HOURS=false` default):** Static `is_open=false` is always enforced; real-time IST `open_hours` checks (including overnight `18:00-02:00`) are implemented and unit-tested but disabled by default for consistent 24/7 judging.
- **Simulation assumptions:** No real money, payment processor, kitchen, or delivery partner is connected. Delivery ETA uses Haversine distance × `1.3` road factor at `20 km/h` + `max(prep_minutes)`. Order tracking uses an accelerated 300-second timestamp-derived lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) that survives process restarts.
- **Dataset redistribution note:** Original organizer dataset files remain unmodified locally (SHA-256 verified). Because `data/README.md` does not state an explicit open redistribution license, `scripts/download_dataset.py` is provided to fetch & SHA-256 verify the official archive directly from the organizer CloudFront URL. Owner should confirm dataset redistribution policy with organizers.
- **Known incomplete items / pending owner checks:**
  1. Live 40-intent LLM evaluation run (`evals/run_evals.py`) pending owner `.env` provider credentials.
  2. Persistent cloud deployment & live incognito/remote-MCP verification pending owner hosting authorization.
  3. Physical browser microphone speech-recognition test (Web Speech UI & fallback verified in Chromium; physical mic requires owner device verification).
  4. `npm audit --omit=dev` flags a transitive `postcss` advisory nested inside `next@15.5.31` (fix requires breaking upgrade to Next.js 16; not applicable to runtime untrusted CSS since Tailwind CSS is compiled statically at build time).

---

## Deployment Instructions

Deploy both services (`Dockerfile.backend` + `Dockerfile.web`) with a persistent PostgreSQL 16 database (e.g., Railway, Render, Fly.io, or Coolify — ensure persistence through 31 January 2027):

1. Provision a persistent PostgreSQL database and set `DATABASE_URL`.
2. Configure backend env vars (`JWT_SECRET`, `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, `WEB_ORIGIN`, `MCP_BASE_URL`, `ENFORCE_OPEN_HOURS=false`).
3. Ensure reverse proxy disables response buffering for SSE (`/api/chat`, `/api/orders/*/stream`) and preserves `/mcp` without trailing-slash redirects.
4. Set `NEXT_PUBLIC_API_BASE_URL` on the web container build/runtime to the public HTTPS backend origin (or unified reverse-proxy origin).
5. Verify deployed endpoints:
   ```bash
   .venv/bin/python scripts/smoke_mcp.py --base-url https://<PUBLIC_BACKEND_URL>
   BASE_URL=https://<PUBLIC_WEB_URL> API_URL=https://<PUBLIC_BACKEND_URL> npx playwright test
   ```

---

## AI Usage Log (Mandatory Truthful Disclosure)

| Date | AI Tool | Work Assisted | Human Verification / Correction | Evidence |
|---|---|---|---|---|
| 26 Dec 2026 | ChatGPT | Initial competition analysis, architecture planning, handoff specs, and dataset audit | Specification reviewed and accepted by participant | `specs/` |
| 26 Dec 2026 | Claude | Scope reduction and three binding safety decisions (no model `place_order`, DB-persisted chat restrictions, truthful AI log) | Safety principles locked by participant | [AGENTS.md](AGENTS.md) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Implemented full v1.0 backend, Alembic schema, idempotent seed, SafeCart, ConfirmLock, official Streamable HTTP `/mcp` server, Next.js 15 workspace, Dockerfiles, and 15 baseline tests. Caught & fixed 4 defects: (1) `FastMCP` single-use session manager per app, (2) SQLAlchemy stale `cart.items` cache, (3) Yes Gate apostrophe handling for `"don't order"`, (4) PostgreSQL `FOR UPDATE` deadlock with nested MCP tool sessions. | Local checkpoint committed (`b32058b`); pending participant review | `pytest` (15/15), `ruff` (0), `next build` (0), `smoke_mcp.py` |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Release engineering & agent optimization upgrade: implemented provider-independent LLM layer (`backend/app/llm_provider.py` supporting Gemini, OpenRouter, Groq, OpenAI, Ollama, custom + retries + opt-in fallback + `scripts/verify_llm.py`), read-only policy-fingerprinted catalogue cache (`backend/app/cache.py`), lightweight LangGraph `StateGraph` orchestrator (`backend/app/agent_graph.py` with zero-LLM capability routing, parallel reads / sequential mutations, and deterministic self-verification), security headers & rate limiting, reproducible dataset downloader (`scripts/download_dataset.py`), conversation persistence on refresh, system-font layout, favicon, expanded 24-test PostgreSQL suite, real Chromium Playwright E2E across 4 viewports with 4 real screenshots, and local caching/routing benchmark. Caught & fixed 3 real bugs during testing: (1) numbered restaurant names (`Spice House 7` / closed venues) fuzzy-matching unrelated restaurants in `_query_match_score`, (2) global vs query-matched `blocked_counts` misattributing `NOT_FOUND` as `ALLERGEN_CONFLICT`, (3) duplicate mobile Cart CTA button and missing favicon 404 spotted during Chromium E2E. | **Pending participant code review, `.env` LLM key setup, live 40-intent eval run, physical mic test, and cloud deployment** | `pytest` (24/24 on Postgres), `ruff` (0), `next build` (0), Playwright Chromium E2E passed (0 console errors), `benchmark_engine.py` |
