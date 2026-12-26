# Twiggy Genie V3.0.1 — Architecture

> **Governing Principle:** *Advanced intelligence underneath. Effortless simplicity on the surface.*  
> **Safety Law:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie V3.0.1 is a modular monolith serving both an installable Next.js 15 PWA (`https://twiggy-genie-ten-nu.vercel.app/`) and external MCP-compatible AI assistants (`https://twiggy-genie-jh1y.onrender.com/mcp`) through a single deterministic, PostgreSQL-backed commerce, Pareto optimization, counterfactual, trust, rescue, and policy engine.

---

## 1. System Architecture

```mermaid
flowchart TD
    U["Next.js 15 PWA on Vercel (Chat, Cart, Food Passport, Autopilot, Group Dining, Voice)"] -->|Bearer JWT + Idempotency-Key + SSE| API["FastAPI on Render + Security Headers + OTel Telemetry + /healthz /readyz"]
    API --> GATE["Deterministic Yes Gate (EN/Hinglish/Hindi + 2-Step >₹2,000)"]
    API --> EXT["Deterministic Restriction Extractor (EN/Hinglish/Hindi)"]
    API --> EXP["Genie Express (0-LLM Fast Paths)"]
    EXP --> NEG["Genie Negotiator (Pareto-Frontier Multi-Objective Optimizer)"]
    EXP --> WI["Advanced What-If Engine (Minimal Safe Counterfactuals)"]
    API --> GRAPH["Lightweight LangGraph StateGraph (Zero Extra LLM Calls)"]
    GRAPH -->|"Safe 9-Tool Subset (NO place_order)"| LLM["6-Provider LLM + Circuit Breaker + Fallback"]
    GRAPH --> MCP["FastMCP (/mcp: 10 Tools + Scoped Auth + 5 MCP Apps UI Resources)"]
    X["External MCP Host / Client"] -->|Streamable HTTP + Scoped Bearer JWT| MCP
    GATE --> SVC["Shared Commerce, SafeCart, ConfirmLock, Trust, Rescue, Passport, Autopilot & Groups"]
    EXT --> SVC
    NEG --> SVC
    WI --> SVC
    MCP --> SVC
    SVC --> PROV["CommerceProvider Abstraction (SeededSimulationProvider — Isolated)"]
    SVC <-->|"Policy-Fingerprinted Read-Only Cache"| CACHE[(Catalogue & Query Cache)]
    SVC --> PG[(PostgreSQL 16 + Alembic 0001..0004)]
```

---

## 2. Relational Data Model & Migrations (`0001` → `0004`)

Defined in [backend/app/models.py](backend/app/models.py) and migrated via Alembic `0001`–`0004` ([0004_v3_0_production.py](migrations/versions/0004_v3_0_production.py)):

- **Core Commerce & Auth:** `users`, `profiles` (`user_id`, `city`, `address`, `lat`, `lng`, `diet`, `allergens`, `default_budget`, `version`, plus `preferred_cuisines`, `preferred_spice_level`, `delivery_notes`, `household_preferences`, `passport_version`), `restaurants` (unmodified exact IDs), `dishes` (unmodified exact IDs), `carts` (one active cart per user, `restaurant_id` nullable, `version`, DB-persisted `restrictions` JSON), `cart_items` (`cart_id`/`dish_id` unique, positive bounded quantity), `confirmations` (opaque single-use token, cart/profile versions, canonical snapshot JSON, amount, 5-minute `expires_at`, `consumed_at`, `invalidated_at`, `high_value_first_confirmed_at`, unique `order_id`), `orders` (with `decision_receipt_json`), `order_items` (immutable snapshot), `conversations`, `chat_messages`, `revoked_tokens`.
- **Reliability & Group Dining:** `idempotency_keys`, `group_sessions`, `group_members`, `group_cart_items`.
- **V3.0 Production Tables:**
  - `food_passport_snapshots`: versioned snapshots on every explicit update or JSON import.
  - `saved_meal_plans`: Genie Autopilot recurring meal plans (`auto_order_enabled` strictly `false` in service layer).
  - `mcp_access_tokens`: metadata-only audit trail for scoped personal MCP credentials (`jti`, `label`, `token_prefix`, `scopes_json`, `expires_at`, `revoked_at`, `last_used_at`; raw JWT never stored).
  - `recovery_events`: Genie Rescue durable state-machine records (`DETECTED` → `RECONCILED` → `RECOVERABLE` | `BLOCKED` → `USER_REVIEW` → `COMPLETED`).

---

## 3. Core Intelligence, Safety & MCP Modules

### 3.1 SafeCart, Persisted Restrictions & Ranking Grounding ([backend/app/policies.py](backend/app/policies.py), [backend/app/commerce.py](backend/app/commerce.py), [backend/app/agent_graph.py](backend/app/agent_graph.py))
- Profile diet and allergens are authoritative and cannot be weakened by chat or MCP tool arguments; chat-stated restrictions persist in PostgreSQL (`carts.restrictions` and durable profile allergens) so separate authenticated MCP clients enforce them identically.
- Raw `restaurant.description` strings (which contain prompt-injection traps in the dataset) are intentionally stripped from all MCP tool responses, REST search/menu responses, and LLM prompts.
- `search_restaurants` exposes deterministic `sort_by` (`relevance`, `rating`, `price`, `eta`, `distance`) with match-tier preservation so exact/full-token matches always rank ahead of weak partial matches. `verify_grounded_response` deterministically catches hallucinated order placements, unverified order IDs, ungrounded dish IDs, and unsupported claims about included sides not present in catalogue dish names.

### 3.2 Genie Food Passport ([backend/app/food_passport.py](backend/app/food_passport.py))
- Separates 4 distinct layers: (1) Hard Safety Restrictions (permanent diet & allergens), (2) Explicit Session Constraints (DB-persisted on cart), (3) Learned Soft Preferences (user-controllable), (4) Contextual Recommendations (IST meal period).
- Safe JSON export strictly strips street address, GPS coordinates, email, user ID, tokens, and credentials. Safe JSON import enforces a 16 KB cap, recursively rejects smuggled sensitive fields, unions allergens, and intersects diets so existing safety protections are never silently weakened.

### 3.3 Genie Negotiator ([backend/app/optimizer.py](backend/app/optimizer.py))
- Satisfies all hard constraints first (authenticated diet, allergens, budget, open restaurant, ETA cap, multi-diner rules).
- Extracts the exact **Pareto frontier** across `(total_amount, eta_minutes, -avg_rating, -course_variety)` and selects up to 3 distinct non-dominated plans (*Best Value*, *Fastest Delivery*, *Best Rated / Balanced Choice*) with verified catalogue-only trade-offs.

### 3.4 Genie Trust & Genie Rescue ([backend/app/trust.py](backend/app/trust.py), [backend/app/recovery.py](backend/app/recovery.py))
- **Genie Trust** classifies dish allergen provenance (`catalogue_declared`, `merchant_verified`, `unknown`, `conflicting`) without mutating dataset records and fails safely (`safe_to_order=False`) on missing/unknown/conflicting metadata.
- **Genie Rescue** unifies PostgreSQL `Idempotency-Key` protection with authoritative state reconciliation (`POST /api/rescue/reconcile`), invalidating stale confirmations and requiring renewed user confirmation before any placement.

### 3.5 Genie Secure Connect, Scoped MCP & ConfirmLock ([backend/app/auth.py](backend/app/auth.py), [backend/app/mcp_server.py](backend/app/mcp_server.py))
- Enforces least-privilege scopes (`catalogue:read`, `cart:read`, `cart:write`, `orders:preview`, `orders:place`, `orders:track`, `orders:cancel`) per MCP tool via `mcp_current_scopes` ContextVar, rejects invalid/empty scope lists (`422`), and blocks personal MCP tokens from accessing REST/SSE endpoints (`403 MCP_TOKEN_REST_FORBIDDEN`).
- Evaluator tokens (`POST /api/eval/token`) and standard access tokens preserve full backward-compatible 10-tool access; Genie's own LLM loop strictly excludes `place_order` and `acknowledge_high_value` completely.

### 3.6 Commercial Provider Isolation, Concurrency & Observability ([backend/app/providers.py](backend/app/providers.py), [backend/app/observability.py](backend/app/observability.py), [backend/app/db.py](backend/app/db.py))
- `CommerceProvider` Protocol keeps `SeededSimulationProvider` isolated from future commercial slots; `POST /api/eval/token` is unconditionally bound to `SIMULATION`.
- PostgreSQL connection pool (`pool_size=20`, `max_overflow=30`) pairs with immediate read-only auth connection release (`db.commit()` with `expire_on_commit=False`), short-lived per-tick SSE sessions, `FOR UPDATE` row locking with clean rollback on early rejection, and explicit `confirm_high_value_step=True` two-step approval on >₹2,000 individual and group orders.
- OpenTelemetry span instrumentation, redacted structured JSON logs, `/healthz`, `/readyz`, and operationally-authorized `/api/ops/metrics` (`X-Ops-Key` / `role="ops"`) expose operational health without leaking prompts, addresses, or credentials.

---

## 4. ETA Model, City-Centre Coordinates & Simulated Order Lifecycle

- **ETA Formula (`backend/app/policies.py`):** Great-circle Haversine distance (`user.lat/lng` → `restaurant.lat/lng`) multiplied by road factor **`1.3`** at **`20 km/h`**, rounded up (`max(1, ceil(road_km / 20 * 60))`), plus maximum dish `prep_minutes` for the restaurant cart.
- **Deterministic City-Centre Fallback Coordinates (`backend/app/config.py`, dataset centroids):**
  - Bengaluru `(12.96801, 77.58710)` · Chennai `(13.06893, 80.27467)` · Delhi `(28.62248, 77.21457)` · Hyderabad `(17.38923, 78.48036)` · Mumbai `(19.05897, 72.87822)` · Pune `(18.51159, 73.87447)`
- **Open-Hours Policy:** `restaurant.is_open=false` is **always** blocked across search, menu, cart, preview, and placement. `ENFORCE_OPEN_HOURS=false` is the default so automated evaluations remain reproducible at any hour of the day; when enabled, `is_within_open_hours()` evaluates IST windows including overnight ranges (e.g., `18:00-02:00`).
- **Timestamp-Reconciled 5-Minute Lifecycle:** Persisted `placed_at` UTC timestamps drive deterministic stage reconciliation across restarts (no in-memory timers as sole source of truth): `0s PLACED` → `15s ACCEPTED` → `45s PREPARING` → `180s OUT_FOR_DELIVERY` → `300s DELIVERED`. Cancellation is allowed strictly while `PLACED` or `ACCEPTED`.

---

## 5. Deployment Topology & Key Engineering Trade-Offs

| Area | Decision / Trade-Off | Rationale & Known Limitation |
|---|---|---|
| **Public Cloud Hosting** | Vercel (Next.js 15 frontend) + Render free-tier web service (FastAPI/FastMCP backend) + managed PostgreSQL | Zero paid infrastructure; TLS/HTTPS on all endpoints. **Trade-off:** Render free-tier web services sleep after ~15 min idle, incurring a ~30–60s cold start on the first request; owner monitoring is required to keep services available through 31 Jan 2027. |
| **Single-Restaurant Cart** | One restaurant per active cart; never silently clears cart on conflict | Keeps ETA calculation, ConfirmLock totals, and group checkout atomic and realistic; cross-restaurant switches require explicit user removal/clear. |
| **Exact Integer INR Totals** | `total = sum(price × qty)` with zero invented taxes, delivery fees, or surge charges | Preserves exact dataset transparency and avoids confusing evaluator budget checks. |
| **External MCP Consent Boundary** | External `/mcp` exposes `place_order(confirmation_id, acknowledge_high_value)`; Genie LLM does **not** | Required by the competition MCP contract for automated evaluation. The MCP protocol itself cannot cryptographically prove a human clicked approve inside an external host, so the server enforces single-use unexpired `confirmation_id`, snapshot binding, and `acknowledge_high_value=true` for >₹2,000 while documenting that external MCP hosts own human consent. |
| **Allergen & Ingredient Metadata** | Strict fail-safe filtering on the 7 catalogue-declared allergens; no ingredient/side-dish claims | Dataset provides dish names and 7 allergen flags only — not full ingredient lists, included accompaniments, or kitchen cross-contact guarantees. |
| **MCP Apps UI Resources** | 5 sandboxed `ui://twiggy-genie/*` resources (`text/html;profile=mcp-app`, empty CSP) + structured JSON fallback | Verified programmatically over live HTTPS `/mcp` (6/6 checks) and manually by the owner in external **MCP Inspector v2.21.0** on `https://twiggy-genie-jh1y.onrender.com/mcp` (Bearer auth, MCP initialization, app discovery, tool execution, and external HTML rendering succeeded for all 4 tool-linked Apps; UI currently displays raw structured results inside the rendered HTML). **Claude Desktop** and **Cursor** compatibility has not been tested; non-rendering hosts receive structured JSON fallback. |
