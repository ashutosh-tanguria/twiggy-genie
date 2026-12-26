# Build status — resume here

Updated: 26 Dec 2026. **Full application implemented and verified locally against real PostgreSQL, real Streamable HTTP MCP client, and production Next.js standalone build. Remaining blockers are strictly external owner credentials (LLM API key, hosting/DB deployment, public GitHub push).**

| Gate | State | Evidence / blocker |
|---|---|---|
| 0 | **PASSED** | Python 3.12 `.venv`, `pyproject.toml`, `requirements.lock`, git initialized, all 6 dataset SHA-256 hashes verified unchanged |
| 1 | **PASSED** | Alembic `0001_initial` on real PostgreSQL (`pgserver`), idempotent seed (120 restaurants / 3,000 dishes exact IDs), Argon2id + JWT + logout revocation, `POST /api/eval/token` isolated users (`test_a01`, `test_a02_a16`) |
| 2 | **PASSED** | Commerce search/menu/cart/ETA/near-miss, SafeCart (4 diets, 7 allergens + Hinglish aliases, closed rule, budget), DB-persisted chat restrictions enforced across independent MCP calls (`test_a03..a11`, `test_a06_a07_a10_a29`) |
| 3 | **PASSED** | ConfirmLock (5-min expiry, snapshot hash, high-value >₹2,000, 4-thread Postgres concurrency test = 1 order, idempotent replay), 5-min timestamp simulator, cancel pre-PREPARING, official Streamable HTTP `/mcp` with all 10 tools (`test_a13..a24`, `test_real_mcp_streamable_http_end_to_end`, `scripts/smoke_mcp.py`) |
| 4 | **LOCAL READY / BLOCKED ON HOSTING** | `Dockerfile.backend`, `Dockerfile.web`, `docker-compose.yml`, `scripts/start_backend.sh` built & live-tested locally; public cloud deploy requires owner hosting credentials |
| 5 | **CODE COMPLETE / BLOCKED ON LLM KEY** | Bounded single-loop agent (`backend/app/agent.py`), Gemini & OpenAI-compatible adapters, Yes Gate (no `place_order` for model, 2-step >₹2,000), `test_agent_yes_gate.py` passed; live LLM E2E requires `LLM_API_KEY` |
| 6 | **PASSED (BUILD + LIVE SSR)** | Next.js 15 + Tailwind warm ivory/orange workspace (`web/src/*`), streaming SSE chat, collapsible tool trace, dish/preview/tracking cards, live cart + mobile drawer, Hinglish, browser voice, 4 isolated safety demos; `tsc --noEmit` & `next build` (0 errors); live standalone server HTTP 200 verified; Playwright spec ready at `web/e2e/twiggy.spec.ts` |
| 7 | **HARNESS READY / BLOCKED ON LLM KEY** | `evals/run_evals.py` & `evals/assertions.py` implemented for all 40 official intents; adversarial suite A01–A30 automated & passing on PostgreSQL; awaiting `LLM_API_KEY` to execute real 40-intent LLM benchmark |
| 8 | **DEFERRED / OPTIONAL** | Native React ConfirmLock cards complete; external MCP Apps intentionally omitted until P0 deployed & 40 evals run |
| 9 | **DOCS READY / PENDING DEPLOY & EVALS** | Root `README.md` (with AI usage log), `ARCHITECTURE.md`, `specs/WALKTHROUGH.md` written; final release verification pending live deploy + 40-intent run + participant code review |

## Latest checkpoint

- **Tests executed & passed (26 Dec 2026):**
  - `.venv/bin/ruff check backend migrations scripts evals` → `All checks passed!`
  - `.venv/bin/pytest -v backend/tests` → `15 passed, 0 failed in 3.29s` (against real PostgreSQL via `pgserver`)
  - `cd web && npm run typecheck && npm run build` → `0 errors`, standalone bundle compiled (`121 kB` First Load JS)
  - Live PostgreSQL + Uvicorn + Next.js standalone + `scripts/smoke_mcp.py` → `ALL MCP SMOKE CHECKS PASSED`
- **Real defects caught & fixed during implementation:**
  1. `FastMCP` `StreamableHTTPSessionManager.run()` can only run once per instance → `create_app()` now instantiates a fresh MCP server/session manager per app.
  2. SQLAlchemy `expire_on_commit=False` retained empty `cart.items` cache in same-session tests → fixed via `cart.items.append(...)` + `populate_existing=True`.
  3. Yes Gate quote check rejected apostrophe in `"don't order"` → fixed regex to reject quotes while allowing contractions.
  4. PostgreSQL `SELECT ... FOR UPDATE` lock in `apply_chat_restrictions` deadlocked nested MCP tool session when no restriction changed → fixed by skipping lock when no constraint extracted, rolling back unchanged inspections, and committing outer session before MCP dispatch.
- **Live URL:** Not yet deployed (awaiting owner hosting choice/credentials).
- **Real 40-intent LLM evals:** Not yet run (awaiting owner `LLM_API_KEY`).
- **Exact owner actions required next:**
  1. Provide `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` in `.env`, then run `.venv/bin/python evals/run_evals.py` to execute all 40 official intents and inspect/fix any real model failures.
  2. Authorize & configure persistent PostgreSQL + container hosting (e.g. Railway / Coolify / Render / Fly.io) using `docker-compose.yml` or `Dockerfile.backend` + `Dockerfile.web`, then run `.venv/bin/python scripts/smoke_mcp.py --base-url https://<LIVE_BACKEND_URL>`.
  3. Run Playwright E2E in a Chromium-equipped environment (`BASE_URL=https://<LIVE_WEB_URL> npx playwright test web/e2e/twiggy.spec.ts`) and verify incognito signup/login, voice, and mobile flows.
  4. Confirm organizer dataset redistribution terms, review all central files in `specs/WALKTHROUGH.md`, push to a new public GitHub repo (created after 21 Dec 2026), and submit manually on the competition dashboard.
