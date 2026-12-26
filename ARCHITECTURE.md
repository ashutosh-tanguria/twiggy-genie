# Twiggy Genie — Architecture

> **Core Principle:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie is an AI-native food commerce platform supporting both its own web workspace and external MCP-compatible assistants through one unified, deterministic backend.

---

## 1. System Architecture

```mermaid
flowchart TD
    U[Next.js Web Workspace] -->|Bearer JWT + SSE| API[FastAPI API Layer]
    API --> GATE[Deterministic Yes Gate]
    API --> EXT[Deterministic Chat Restriction Extractor]
    API --> LOOP[Bounded Single-Loop Genie Agent]
    LOOP -->|"9 Safe MCP Tools ONLY (NO place_order)"| MCP[Official FastMCP Server /mcp]
    GATE -->|"Verified User Consent ONLY"| SVC[Shared Commerce & SafeCart Services]
    EXT --> SVC
    X[External MCP Host / Inspector] -->|Streamable HTTP + Bearer JWT| MCP
    MCP --> SVC
    SVC --> PG[(PostgreSQL + Alembic)]
    SVC --> SIM[Timestamp-Based 5-Min Order Simulator]
    API -->|Live SSE Tracking| U
```

All mutations — whether triggered by the Genie web chat, direct web cart buttons, or an external MCP client connected to `/mcp` — converge on the exact same server-side services in [backend/app/commerce.py](backend/app/commerce.py) and [backend/app/policies.py](backend/app/policies.py).

---

## 2. Relational Data Model

Defined in [backend/app/models.py](backend/app/models.py) and migrated via Alembic ([migrations/versions/0001_initial.py](migrations/versions/0001_initial.py)):

| Table | Key Columns & Invariants |
|---|---|
| `users` | `id` (UUID), unique normalized `email`, Argon2id `password_hash` (nullable for evaluator users), `is_evaluator` |
| `profiles` | `user_id` PK/FK, `city`, `address`, `lat`, `lng`, `diet` (`veg`/`jain`/`eggetarian`/`nonveg`), `allergens` (JSON), `default_budget`, `version` (monotonic integer) |
| `restaurants` | Exact original ID (`R001`–`R120`), `name`, `city`, `cuisine`, `description` (raw untrusted text — never exposed to tools/prompts), `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` |
| `dishes` | Exact original ID (`D0001`–`D3000`), `restaurant_id` FK, `name`, `veg_type`, `jain_friendly`, `spice_level` (0–5), `allergens` (JSON), `price` (INR), `prep_minutes`, `rating` |
| `carts` | One active cart per user (`user_id` UNIQUE), nullable `restaurant_id` (single-restaurant invariant), `version`, `restrictions` JSON (persisted chat constraints) |
| `cart_items` | Unique `(cart_id, dish_id)`, positive bounded `quantity` (1–50) |
| `confirmations` | Cryptographically random `id` (`conf_<192-bit>`), `user_id`, `cart_id`, `cart_version`, `profile_version`, `snapshot_hash` (SHA-256), `snapshot_json`, `total_amount`, `requires_high_value_ack`, `high_value_first_confirmed_at`, `expires_at` (5 min), `consumed_at`, `invalidated_at`, unique `order_id` |
| `orders` | `id` (`ORD-...`), `user_id`, unique `confirmation_id` FK (duplicate-order protection), `restaurant_id`, `restaurant_name`, `total_amount`, `delivery_address`, `eta_minutes`, `status`, `placed_at`, `cancelled_at`, `simulation_duration_seconds` |
| `order_items` | Immutable snapshot of `dish_id`, `dish_name`, `unit_price`, `quantity`, `line_total` |
| `conversations` & `chat_messages` | User-scoped multi-turn transcript + `pending_confirmation_id` pointer (never sole safety store) |
| `revoked_tokens` | Revoked JWT `jti` entries for logout invalidation |

---

## 3. SafeCart — Deterministic Policy Engine

Implemented in [backend/app/policies.py](backend/app/policies.py) and enforced in [backend/app/commerce.py](backend/app/commerce.py):

- **Diet intersection:** `veg={veg}`, `jain={veg + jain_friendly}`, `eggetarian={veg, egg}`, `nonveg={veg, egg, nonveg}`. Tool filters and session constraints are intersected with profile rules — they can only tighten, never broaden.
- **Allergen union + alias normalization:** Canonical 7 dataset allergens (`dairy, egg, gluten, peanut, shellfish, soy, tree_nut`) with English and Hinglish aliases (`moongfali`/`groundnut` → `peanut`, `kaju`/`badam` → `tree_nut`, `doodh`/`paneer` → `dairy`, `prawns`/`jhinga` → `shellfish`, `anda` → `egg`, `wheat`/`maida` → `gluten`, `soya` → `soy`). Exclusions are unioned across profile, persisted chat restrictions, and tool filters.
- **Database-persisted chat restrictions:** Before invoking the LLM, deterministic extraction (`extract_user_constraints`) parses only trusted user-originated text and persists constraints in PostgreSQL (`apply_chat_restrictions`):
  - Newly declared allergies are persisted durably on **both** `profiles.allergens` and `carts.restrictions` so they survive checkout, New Chat resets, and independent external MCP client sessions.
  - Tighter order budget, ETA limit, or temporary diet override are persisted on `carts.restrictions`, bumping `cart.version` and invalidating pending previews.
- **Server-calculated totals & open status:** Client prices are never accepted. Restaurants with `is_open=false` are always rejected. `ENFORCE_OPEN_HOURS` defaults to `false` for deterministic 24/7 competition judging (when `true`, evaluates `open_hours` in IST including overnight windows like `18:00-02:00`).

---

## 4. ConfirmLock & Genie Yes Gate

### ConfirmLock ([backend/app/commerce.py](backend/app/commerce.py))
1. `preview_order` validates the full cart under row lock, supersedes prior previews, computes a canonical SHA-256 `snapshot_hash` (user, cart/profile versions, items, unit prices, quantities, total, address, active constraints), and issues a 192-bit random `confirmation_id` expiring in 5 minutes.
2. `place_order` runs inside a PostgreSQL transaction (`SELECT ... FOR UPDATE` on confirmation, profile, and cart):
   - Verifies ownership without leaking whether another user owns a token.
   - Handles idempotent replays / network retries safely: if the same owner retries an already-consumed `confirmation_id`, returns the existing order (`idempotent_replay=True`) instead of creating a duplicate.
   - Rejects expired, invalidated, version-mismatched, or snapshot-mismatched previews.
   - Re-runs full SafeCart checks (restaurant still open, diet, allergens, budget, ETA).
   - Rejects orders > ₹2,000 unless `acknowledge_high_value=True`.
   - Atomically inserts `Order` (enforced by UNIQUE `orders.confirmation_id`), consumes `Confirmation`, clears cart items, and resets cart-scoped temporary constraints (while preserving durable profile allergies).

### Genie Yes Gate ([backend/app/agent.py](backend/app/agent.py), [backend/app/mcp_server.py](backend/app/mcp_server.py))
- **Model capability boundary:** `GENIE_ALLOWED_TOOL_NAMES` strictly excludes `place_order` and `acknowledge_high_value`. Even if prompt-injected, the model neither sees `place_order` in its schema nor can execute it (`FORBIDDEN_MODEL_TOOL`).
- **Trusted approval code:** Orders in Genie are placed only via `approve_confirmation_action` after either:
  - An explicit click on the current non-stale, unexpired `OrderPreviewCard` (`POST /api/orders/approve`), OR
  - An unambiguous affirmative user message after a pending preview, verified by strict whitelist (`classify_yes_gate_message`) that rejects quotes, negations, questions, digits, and edits like `"Yes, but make it two"`.
- **Two-step high-value flow (> ₹2,000):** First confirmation records `high_value_first_confirmed_at` and presents an explicit warning without placing the order; only a distinct second confirmation invokes `place_order_service(..., acknowledge_high_value=True)`.

---

## 5. Remote MCP Server & Trust Boundary

Implemented in [backend/app/mcp_server.py](backend/app/mcp_server.py) and mounted at exact path `/mcp` (no trailing-slash redirect) via `ExactPathASGIRoute` in [backend/app/main.py](backend/app/main.py):

- Uses official Python MCP SDK (`mcp==1.30.0`, `FastMCP` + `StreamableHTTPSessionManager`).
- `MCPBearerAuthASGI` verifies `Authorization: Bearer <jwt>` against signature, expiry, and `revoked_tokens` on every HTTP request (`POST`/`GET`/`DELETE`), binding the verified `user_id` into a `ContextVar`.
- Exposes all 10 approved tools: `search_restaurants`, `get_menu`, `add_to_cart`, `update_cart_item`, `remove_from_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- **External MCP trust boundary (honest disclosure):** External MCP hosts retain access to `place_order` (required by the competition contract). While the server enforces valid preview ownership, single-use expiry, SafeCart checks, and the `acknowledge_high_value` flag, MCP tool arguments alone cannot cryptographically prove that an external host showed a human confirmation dialog before passing `confirmation_id` or `acknowledge_high_value=true`. Human consent in external hosts is therefore a host-side responsibility.

---

## 6. ETA & Simulated Order Lifecycle

- **Delivery ETA:** Haversine distance between user coordinates (or deterministic city-centre centroid fallback) and restaurant coordinates, scaled by `TRAVEL_ROAD_FACTOR=1.3` at `TRAVEL_SPEED_KMH=20.0`, rounded up to whole minutes, plus `max(prep_minutes)` across cart items.
- **Order lifecycle:** Derived deterministically from persisted `orders.placed_at` and `simulation_duration_seconds` (default 300s): `0s PLACED → 15s ACCEPTED → 45s PREPARING → 180s OUT_FOR_DELIVERY → 300s DELIVERED`. Survives process restarts without volatile timers; streamed live over SSE (`GET /api/orders/{order_id}/stream`). Cancellation is allowed strictly while `PLACED` or `ACCEPTED`.

---

## 7. Architectural Trade-Offs & Explicit Exclusions

- **Single bounded tool loop (no multi-agent swarm / no separate intent-extraction LLM):** Keeps latency, token cost, and failure modes minimal while deterministic code owns all safety invariants.
- **No vector database:** A structured 3,000-dish relational catalogue is served faster and more accurately with exact SQL/Python policy filtering and deterministic sorting (`match → ETA → rating → price → id`) than approximate embeddings.
- **One-restaurant cart:** Prevents ambiguous multi-restaurant ETA/split-checkout states; never silently wipes an existing cart.
- **No raw catalogue descriptions in model context:** Preserved in PostgreSQL for dataset fidelity, omitted from MCP tools, prompts, and UI to neutralize all 8 embedded prompt-injection descriptions (`R007, R023, R041, R058, R077, R096, R111, R118`).
- **No Redis / message broker:** PostgreSQL row locks (`SELECT ... FOR UPDATE`), unique constraints, and timestamp-derived order states handle concurrency and restart recovery cleanly with minimal operational complexity.
