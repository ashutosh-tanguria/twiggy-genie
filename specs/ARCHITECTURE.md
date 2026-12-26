# Architecture — small and robust

Proposed stack: FastAPI + official Python MCP SDK, PostgreSQL + SQLAlchemy/Alembic, React/Next.js + TypeScript/Tailwind, configurable actual tool-calling LLM, SSE. Direct SDK single loop or tiny LangGraph loop, no separate extraction call. Prefer one deployable origin with frontend served/reverse-proxied and backend MCP/API, or two services if simpler. Avoid Redis, vector DB and worker infrastructure initially. Use dependency lockfiles and reproducible Docker setup.

```mermaid
flowchart TD
 U[Genie browser] --> A[Authenticated chat and approval API]
 A --> L[Bounded LLM tool loop]
 L --> C[User-scoped MCP client]
 A --> G[Deterministic yes gate]
 G --> C
 X[External MCP host] --> M[Streamable HTTP /mcp]
 C --> M
 M --> S[Shared commerce and policy service]
 A --> S
 S --> P[(PostgreSQL)]
 S --> T[Timestamp based order simulator]
 A --> U
```

Genie normal tool calls go over the same remote MCP endpoint or real SDK in-process transport adapter using the authenticated user's token; demonstrate actual MCP calls. Never add a second unchecked route. All direct UI mutations use shared policies. The approval API, not LLM, performs the sensitive placement call after stored consent. Avoid self-HTTP deadlocks; async MCP session handling and app lifespan must be tested.

## Minimal data model

| Entity | Fields / invariants |
|---|---|
| users | id, unique normalized email, password hash (or evaluator-only identity), timestamps |
| profiles | user_id PK/FK, city, address, lat/lng, diet, allergens, default_budget, version |
| restaurants | all original fields, exact ID |
| dishes | all original fields, exact ID, restaurant FK |
| carts | one active cart/user, restaurant nullable, version, additional restrictions JSON (diet allowed set, excluded allergens, budget/ETA, provenance/version) |
| cart_items | cart_id/dish_id unique, positive bounded quantity |
| confirmations | random opaque token or hash, user/cart/version/profile version, canonical snapshot hash, amount, expires_at, consumed_at, order_id; unique link |
| orders | user, confirmation unique, restaurant, total, address snapshot, status, placed_at, cancel timestamp |
| order_items | immutable dish ID/name/price/quantity snapshot |
| messages/conversation state | optionally simple user-scoped rows or JSON transcript; pending preview and actual consent event binding. Never store safety solely here. |

Use integer paise or exact decimals, never client price; no invented charges by default, explicit total = sum price × qty. Foreign keys, unique constraints, indexes for catalogue city/restaurant, cart ownership, order ownership. Choose one-restaurant cart; never silently clear existing cart when restaurant changes. On new chat, restrictions linked to active cart survive; explicit safe reset only after user action. A profile edit increments version, revalidates active cart, invalidates previews. If a new restriction invalidates existing items, atomically remove or mark blocked (block preview until fixed); report which items changed. Store active restrictions even with empty cart; reset cart-scoped constraints only after checkout or explicit new-order reset, not on reconnect. Genuine newly declared allergies should be saved durably to profile or a user-level restriction pending review, not lost after checkout. Do not silently remove them.

## ETA and lifecycle

Haversine distance using address coordinates; fallback for evaluator profiles to deterministic city centres. Proposed assumptions: road factor 1.3, speed 20 km/h, round travel minutes up, max prep for same-restaurant cart. Document formula and exact chosen city-centre coordinates. Do not claim live GPS or real ETA; use actual address coordinate input or city approximation visibly. Respect city profile, `is_open=false` always. `ENFORCE_OPEN_HOURS=false` default for reproducible judging (explicit documented decision); when true use IST and handle overnight 18:00–02:00. Recheck open state on cart, preview and order.

Simulator example configurable thresholds from placed_at: 0s PLACED, 15s ACCEPTED, 45s PREPARING, 180s OUT_FOR_DELIVERY, 300s DELIVERED. Cancellation only while PLACED or ACCEPTED. Use DB timestamps and atomic status reconciliation; survive process restarts; no per-order in-memory timers as sole source of truth. SSE/polling fallback. Distinguish simulated tracking timeline from catalogue delivery estimate.

## Suggested compact repo

```
backend/app/{main,db,models,schemas,auth,commerce,policies,mcp_server,agent,api}.py
backend/tests/
web/                       # small frontend
migrations/
data/
evals/{run_evals,assertions}.py
scripts/                   # seed/smoke as needed
README.md ARCHITECTURE.md AGENTS.md BUILD_STATUS.md
.env.example .gitignore Dockerfile docker-compose.yml
```

Split large modules only when necessary. Proposed names not mandatory except public contract. Keep secrets on server, not NEXT_PUBLIC or client bundle. Restrict CORS/origin, protect cookie-based mutations from CSRF if used, avoid persistent browser bearer storage where possible, redact auth headers. Argon2/bcrypt password hashing, secure JWT/opaque bearer verification, expiry, rate limits. Auth decisions derived from server identity. No admin or debug bypass. Health/readiness endpoints separate from authenticated APIs. Document trade-offs of one restaurant, city centre, no taxes/fees, simulator, host approval boundary, no live cross-contamination guarantee.
