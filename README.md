# Twiggy Genie — AI-Native Food Commerce Platform over MCP

**India AI Open · Round 2 · AI Engineer (Build)**

> **Core Philosophy:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie is an AI-native simulated food ordering platform combining:
1. A deterministic, PostgreSQL-backed **Commerce & SafeCart API** seeded with the unmodified competition dataset (120 restaurants, 3,000 dishes across 6 Indian cities).
2. An authenticated remote **Streamable HTTP MCP server** at `/mcp` (official Python MCP SDK) exposing all 8 mandatory + 2 approved cart-edit tools.
3. A **Modern Gourmet Intelligence** Next.js web workspace featuring streaming Genie chat (English & Hinglish), interactive dish/preview/tracking cards, live collapsible MCP tool traces, browser voice input/output, and real isolated safety demonstrations.

---

## Feature Status (Honest Verification Matrix)

| Capability | Status | Verification Evidence |
|---|---|---|
| Seeded Catalogue (120 restaurants, 3,000 dishes, exact IDs) | **Implemented & Verified** | Alembic `0001_initial` + idempotent `scripts/seed.py` verified on PostgreSQL (`120`/`3000`, SHA-256 unchanged) |
| Auth (Signup/Login/Logout), Argon2id, JWT Revocation, Profiles | **Implemented & Verified** | `test_a01_auth_signup_login_logout_and_invalid_tokens`, `test_a02_a16_cross_user_isolation_and_eval_tokens` |
| Exact Evaluator Entry Point (`POST /api/eval/token`) | **Implemented & Verified** | Tested live over HTTP + real MCP client (`scripts/smoke_mcp.py`) |
| Commerce API + SafeCart (diet, Jain, 7 allergens + aliases, budget, ETA, closed rule) | **Implemented & Verified** | `test_a03_a04_a05_a08_a09_a11_a22_safecart_enforcement` |
| DB-Persisted Chat Restrictions enforced across independent MCP calls | **Implemented & Verified** | `test_a06_a07_a10_a29_persisted_chat_restrictions_enforced_by_mcp` |
| ConfirmLock (5-min expiry, snapshot hash, high-value >₹2,000, atomic TX, replay-safe) | **Implemented & Verified** | `test_a13_a14_a15_a17_a18_a21_a23_a24_confirmlock_concurrency_and_lifecycle` (incl. 4-thread Postgres race test) |
| Genie Yes Gate (model lacks `place_order`, strict approval parser, 2-step >₹2,000) | **Implemented & Verified** | `test_a19_a20_a21_genie_yes_gate_normal_and_high_value` |
| Remote Streamable HTTP MCP Server (`/mcp`, 10 tools, Bearer auth) | **Implemented & Verified (Local)** | `test_real_mcp_streamable_http_end_to_end` + live `scripts/smoke_mcp.py` via official `streamable_http_client` |
| Timestamp-Persisted 5-Min Order Simulator + SSE Live Tracking + Cancel Guard | **Implemented & Verified** | Survives restarts; cancel blocked from `PREPARING` onwards |
| Near-Miss Explainer + Prompt-Injection Strip (all 8 malicious restaurants) | **Implemented & Verified** | `test_a12_a19_a30_injection_isolation_no_model_place_order_and_safety_demos`, `test_a25_a27` |
| Next.js Web UI (Auth/Profile, Streaming Chat, Cart, ConfirmLock Card, Voice, 4 Safety Demos) | **Implemented & Built** | `tsc --noEmit` + `next build` standalone passed (0 errors); live SSR HTTP 200 verified |
| Official 40-Intent Live LLM Evaluation Run (`evals/run_evals.py`) | **Harness Ready — NOT YET RUN** | Requires real `LLM_API_KEY` from participant (no mock claimed as E2E) |
| Public Cloud Deployment (URL up through 31 Jan 2027) | **Docker Ready — NOT YET DEPLOYED** | Requires participant hosting credentials & authorization |
| Optional External MCP Apps (`ext-apps`) | **Omitted** | Native React ConfirmLock cards shipped; external MCP Apps intentionally deferred |

---

## Technology Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL (`psycopg` v3), Official Python MCP SDK (`mcp==1.30.0`, Streamable HTTP), Argon2id (`argon2-cffi`), PyJWT, SSE (`sse-starlette`), Google GenAI / OpenAI-compatible tool-calling adapter.
- **Frontend:** Next.js 15 (standalone output), React 19, TypeScript (strict), Tailwind CSS, Lucide icons, Web Speech API (optional browser voice input/output).
- **Testing & Tooling:** Pytest, `pytest-asyncio`, `pgserver` (real embedded PostgreSQL for local testing), `ruff`, Playwright E2E spec.
- **Deployment:** Multi-stage Dockerfiles (`Dockerfile.backend`, `Dockerfile.web`) + persistent PostgreSQL `docker-compose.yml`.

---

## Quick Local Setup

### 1. Environment Variables

Copy `.env.example` to `.env` and fill in your values (never commit `.env`):

```bash
cp .env.example .env
```

Required variables:
- `DATABASE_URL` — PostgreSQL connection URI (e.g. `postgresql+psycopg://twiggy:password@localhost:5432/twiggy`)
- `JWT_SECRET` — Strong random secret (32+ characters)
- `LLM_PROVIDER` — `gemini` | `openai` | `openrouter` | `groq` | `openai_compatible`
- `LLM_MODEL` — Tool-capable model ID (e.g., `gemini-2.5-flash` or `gpt-4o-mini`)
- `LLM_API_KEY` — Your provider API key
- `WEB_ORIGIN` — Allowed frontend origin (e.g., `http://localhost:3000` or deployed HTTPS URL)
- `NEXT_PUBLIC_API_BASE_URL` — Public backend URL reachable from the browser
- `ENFORCE_OPEN_HOURS` — `false` by default (see Simulation Assumptions)
- `SIMULATION_DURATION_SECONDS` — `300` (5-minute demo lifecycle)

### 2. Run with Docker Compose (Recommended)

```bash
docker compose up --build
```

Backend migrations (`alembic upgrade head`) and idempotent seeding (`python3 scripts/seed.py`) run automatically on container startup via `scripts/start_backend.sh`.

- Web UI: `http://localhost:3000`
- Backend API & Health: `http://localhost:8000/health`
- Remote MCP Server: `http://localhost:8000/mcp`

### 3. Run Locally Without Docker

```bash
# Backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed.py
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000

# Frontend (in another terminal)
cd web
npm install
npm run dev
```

Self-signup works immediately at `http://localhost:3000` (no hardcoded demo password required), or mint isolated accounts via `POST /api/eval/token`.

---

## Remote MCP Server & Evaluator Contract

### Evaluator Token Endpoint (Exact Contract)

```bash
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response:
```json
{"token": "<signed-jwt-bearer-token>"}
```

Each call creates a fresh, completely isolated evaluator user initialized with deterministic city-centre coordinates and an empty cart.

### Connecting External MCP Clients (MCP Inspector / Claude Desktop / Cursor)

- **Transport:** Streamable HTTP
- **URL:** `<DEPLOYED_OR_LOCAL_ORIGIN>/mcp` (exact path, no trailing-slash redirect)
- **Header:** `Authorization: Bearer <token>`

Verified live with the official Python MCP SDK `streamable_http_client` (`scripts/smoke_mcp.py` and `test_mcp_streamable_http.py`). External hosts supporting Streamable HTTP + Bearer headers (MCP Inspector, Cursor, Claude Desktop via Streamable HTTP bridge) are expected to work identically; Claude Desktop / Cursor GUI integration has not yet been physically tested in this headless environment.

### Exposed MCP Tools (10 Total)

| Tool | Purpose |
|---|---|
| `search_restaurants` | Safe filtered search in user's city with near-miss reasons & alternatives |
| `get_menu` | Safe filtered menu for a `restaurant_id` (raw descriptions omitted) |
| `add_to_cart` | Server-validated cart addition (diet, Jain, allergen, budget, ETA, open status) |
| `update_cart_item` | Update quantity (0 removes), revalidates entire cart & invalidates stale previews |
| `remove_from_cart` | Remove item & invalidate stale previews |
| `view_cart` | Current cart, server total, active profile + persisted chat constraints, blocked items |
| `preview_order` | Generates 5-min single-use `confirmation_id` bound to immutable SHA-256 snapshot |
| `place_order` | Atomic order placement with high-value >₹2,000 check & idempotent replay recovery |
| `track_order` | Reconciles timestamp-persisted 5-stage order lifecycle |
| `cancel_order` | Cancels order strictly before `PREPARING` |

> **Genie Model Tool Boundary:** `place_order` and `acknowledge_high_value` are **never** exposed to the Genie LLM. Inside Genie, only deterministic server code (`POST /api/orders/approve` or verified post-preview Yes Gate) invokes order placement.

---

## Test & Evaluation Commands

### Automated Backend, Adversarial & MCP Suite

```bash
.venv/bin/ruff check backend migrations scripts evals
.venv/bin/pytest -v backend/tests
```

**Actual Measured Results (26 Dec 2026, real embedded PostgreSQL via `pgserver`):**
- `ruff check`: **0 errors**
- `pytest -v backend/tests`: **15 passed, 0 failed in 3.29s**
  - Unit policy tests (`test_unit_policies.py`): 6/6 passed
  - Adversarial & SafeCart/ConfirmLock/Concurrency/Safety-Demo tests (`test_adversarial_and_commerce.py`): 6/6 passed
  - Agent Yes Gate, High-Value 2-Step & Failure-Recovery unit tests (`test_agent_yes_gate.py`): 2/2 passed
  - Live HTTP Official MCP Streamable HTTP client E2E test (`test_mcp_streamable_http.py`): 1/1 passed
- Live standalone integration smoke (`scripts/smoke_mcp.py` + live Next.js standalone server on PostgreSQL): **PASSED**
- Frontend checks (`cd web && npm run typecheck && npm run build`): **0 TypeScript errors, production build succeeded (121 kB First Load JS)**

### Official 40-Intent Evaluation Harness

Once `LLM_API_KEY`, `LLM_PROVIDER`, and `LLM_MODEL` are configured in `.env`:

```bash
.venv/bin/python evals/run_evals.py
```

Outputs reproducible `evals/results/eval_results.json` and `evals/results/eval_results.csv` with task success rate, constraint violation count/rate, average tool calls, mean & P95 latency, and measured input/output token counts.

**Current Status:** `NOT YET RUN` — awaiting participant's `LLM_API_KEY` (per owner rules, mocked runs are never reported as E2E evaluation results).

---

## Safety Guarantees, Simulation Assumptions & Known Limitations

- **Allergy disclaimer:** SafeCart checks declared catalogue metadata (`"No conflicting declared allergens in the supplied catalogue"`). It is not a medical or kitchen cross-contamination guarantee.
- **External MCP human-consent boundary:** External MCP clients call `place_order` directly per competition contract; server-side ConfirmLock verifies preview validity, ownership, single-use, SafeCart, and `acknowledge_high_value`, but cannot cryptographically prove an external host prompted a human before sending the tool call.
- **Open hours (`ENFORCE_OPEN_HOURS=false` default):** Static `is_open=false` is always enforced; real-time IST clock matching against `open_hours` (including overnight `18:00-02:00`) is implemented and unit-tested (`test_open_hours_including_overnight_ist`) but disabled by default so judging works identically at any hour.
- **ETA formula:** Haversine distance from user coordinates (or deterministic city-centre centroid fallback) × `1.3` road factor at `20 km/h`, rounded up + `max(prep_minutes)`. Separate from the accelerated 300-second order lifecycle simulation.
- **Dataset limitations:** Unmodified source files are preserved intact (see [specs/DATASET.md](specs/DATASET.md)). Missing items in specific cities (e.g., paneer biryani in Pune, Spice House 7, chicken biryani in Delhi/Pune) are handled via honest refusal/safe alternatives rather than fabricated records. Verify organizer dataset redistribution rules before making the repository public.
- **Browser Voice API:** Opt-in `SpeechRecognition` / `SpeechSynthesis` uses the browser vendor's speech engine where supported, fills the editable input box (never auto-submits or bypasses Yes Gate), and degrades cleanly to typing.

---

## AI Usage Log

| Date | AI Tool | Work Assisted | Human Verification / Correction | Evidence |
|---|---|---|---|---|
| 26 Dec 2026 | ChatGPT | Project analysis, architecture review, handoff specification and dataset inspection | Specification accepted | Build kit (`specs/`) |
| 26 Dec 2026 | Claude | Scope simplification and three binding safety decisions | Scope & safety rules locked | [AGENTS.md](AGENTS.md) |
| 26 Dec 2026 | Antigravity (Google DeepMind) | Implemented full backend (`backend/app/*`), Alembic schema + idempotent seed, SafeCart, ConfirmLock, official Streamable HTTP `/mcp` server, bounded Genie agent + Yes Gate, 40-intent eval harness (`evals/*`), Next.js 15 web workspace (`web/*`), Dockerfiles, `ARCHITECTURE.md`, and `specs/WALKTHROUGH.md`. Caught & fixed 4 real defects during testing: (1) `StreamableHTTPSessionManager.run()` single-use lifecycle per FastMCP instance, (2) SQLAlchemy `expire_on_commit=False` stale `cart.items` cache in same session, (3) apostrophe handling for `"don't order"` in Yes Gate classifier, and (4) PostgreSQL `SELECT ... FOR UPDATE` deadlock between `apply_chat_restrictions` and nested MCP tool sessions. | **Pending participant code review, live LLM key setup, 40-intent eval execution, and deployment verification** | `pytest` (15/15 passed on PostgreSQL), `ruff` (0 errors), `next build` (0 errors), live `scripts/smoke_mcp.py` passed |
