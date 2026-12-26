# Twiggy Genie — Architecture

> **Core Principle:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie is an AI-native food commerce platform serving both its own web workspace and external MCP-compatible AI assistants through a single deterministic, PostgreSQL-backed policy and commerce engine.

---

## 1. System Architecture

```mermaid
flowchart TD
    U[Next.js Web Workspace] -->|Bearer JWT + SSE| API[FastAPI API Layer + Rate Limit + Security Headers]
    API --> GATE[Deterministic Yes Gate]
    API --> EXT[Deterministic Chat Restriction Extractor]
    API --> GRAPH["Lightweight LangGraph StateGraph (Zero Extra LLM Calls)"]
    GRAPH -->|"Capability Router + Dynamic Safe Tool Subset (9 tools, NO place_order)"| LLM["Provider-Independent LLM Layer (Gemini / OpenRouter / Groq / OpenAI / Ollama / Fallback)"]
    GRAPH -->|"Parallel Read / Sequential Mutation Executor"| MCP[Official FastMCP Server /mcp]
    GRAPH --> VERIFY[Deterministic Grounding Self-Verifier]
    GATE -->|"Verified User Consent ONLY"| SVC[Shared Commerce, SafeCart & ConfirmLock Services]
    EXT --> SVC
    X[External MCP Host / Inspector] -->|Streamable HTTP + Bearer JWT| MCP
    MCP --> SVC
    SVC <-->|"Read-Only Policy-Fingerprinted TTL+LRU Cache"| CACHE[(Catalogue & Query Cache)]
    SVC --> PG[(PostgreSQL + Alembic)]
    SVC --> SIM[Timestamp-Based 5-Min Order Simulator]
    API -->|Single Centralized SSE Stream| U
```

All commerce reads and mutations — whether initiated by Genie web chat, direct web cart controls, or an external MCP client at `/mcp` — execute through the exact same deterministic services in [backend/app/commerce.py](backend/app/commerce.py) and [backend/app/policies.py](backend/app/policies.py).

---

## 2. Relational Data Model

Defined in [backend/app/models.py](backend/app/models.py) and migrated via [migrations/versions/0001_initial.py](migrations/versions/0001_initial.py):

```mermaid
erDiagram
    users ||--|| profiles : has
    users ||--|| carts : owns
    users ||--o{ orders : places
    users ||--o{ conversations : starts
    restaurants ||--o{ dishes : serves
    carts ||--o{ cart_items : contains
    carts ||--o{ confirmations : previews
    confirmations ||--o| orders : authorizes
    orders ||--o{ order_items : snapshots
    conversations ||--o{ chat_messages : stores
```

| Table | Key Columns & Invariants |
|---|---|
| `users` | `id` (UUID), unique lowercase `email`, Argon2id `password_hash` (nullable for evaluator accounts), `is_evaluator` |
| `profiles` | `user_id` PK/FK, `city`, `address`, `lat`, `lng`, `diet` (`veg`/`jain`/`eggetarian`/`nonveg`), `allergens` (JSON), `default_budget`, monotonic `version` |
| `restaurants` | Exact original ID (`R001`–`R120`), `name`, `city`, `cuisine`, `description` (raw untrusted text — never exposed to tools/prompts/cache), `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` |
| `dishes` | Exact original ID (`D0001`–`D3000`), `restaurant_id` FK, `name`, `veg_type`, `jain_friendly`, `spice_level` (1–5), `allergens` (JSON), `price` (INR), `prep_minutes`, `rating` |
| `carts` | One active cart per user (`user_id` UNIQUE), nullable `restaurant_id` (single-restaurant invariant), `version`, `restrictions` JSON (persisted chat constraints) |
| `cart_items` | Unique `(cart_id, dish_id)`, positive bounded `quantity` (1–50) |
| `confirmations` | Cryptographically random `id` (`conf_<192-bit>`), `user_id`, `cart_id`, `cart_version`, `profile_version`, SHA-256 `snapshot_hash`, `snapshot_json`, `total_amount`, `requires_high_value_ack`, `high_value_first_confirmed_at`, `expires_at` (5 min), `consumed_at`, `invalidated_at`, unique `order_id` |
| `orders` | `id` (`ORD-...`), `user_id`, **UNIQUE** `confirmation_id` FK (duplicate-order protection), `restaurant_id`, `restaurant_name`, `total_amount`, `delivery_address`, `eta_minutes`, `status`, `placed_at`, `cancelled_at`, `simulation_duration_seconds` |
| `order_items` | Immutable order-time snapshot of `dish_id`, `dish_name`, `unit_price`, `quantity`, `line_total` |
| `conversations` & `chat_messages` | User-scoped multi-turn transcript, displayed-dish metadata (for multi-turn references & page-refresh persistence), `pending_confirmation_id` pointer |
| `revoked_tokens` | Revoked JWT `jti` entries enforced on both REST and `/mcp` |

---

## 3. Authentication & Isolation Flow

Implemented in [backend/app/auth.py](backend/app/auth.py) and [backend/app/mcp_server.py](backend/app/mcp_server.py):

- Passwords hashed with Argon2id (`argon2-cffi`); tokens signed with HS256 JWT (`sub`, `jti`, `typ`, `iat`, `exp`).
- Logout writes `jti` into `revoked_tokens`; every REST dependency (`get_current_user`) and `/mcp` ASGI wrapper (`MCPBearerAuthASGI`) validates signature, expiry, and revocation.
- `user_id` is derived exclusively from the verified JWT `sub` claim — never from client payloads.
- `POST /api/eval/token` creates a fresh isolated evaluator user with deterministic city-centre coordinates (`CITY_CENTERS`) and an empty cart, returning `{"token": "..."}`.
- Cross-user lookups on confirmations or orders return generic `CONFIRMATION_INVALID` / `NOT_FOUND` without disclosing resource existence.

---

## 4. Provider-Independent LLM & LangGraph Agent Loop

### Provider Abstraction ([backend/app/llm_provider.py](backend/app/llm_provider.py))
- Unified interface supporting `gemini` (native `google-genai` SDK), `openrouter`, `groq`, `openai`, `ollama`, and custom `openai_compatible` endpoints via environment variables alone.
- Normalizes provider errors (`AUTH_ERROR`, `RATE_LIMIT`, `TIMEOUT`, `UNSUPPORTED_TOOLS`, `UPSTREAM_ERROR`, `CONFIG_ERROR`) and redacts any accidental key/bearer substrings (`sanitize_error_text`).
- Bounded retries with exponential backoff + jitter on retryable transient errors only (`429`, `5xx`, timeout, connection error).
- Optional secondary fallback (`LLM_FALLBACK_ENABLED=true`) activates only on transient failures; mid-turn fallback triggers DB cart-state reconciliation before continuing so mutations are never blindly repeated.
- Live capability probe (`verify_provider_capabilities` / `scripts/verify_llm.py`) validates text, native tool calling, structured JSON arguments, and multi-turn tool-result processing.

### Lightweight LangGraph Orchestrator ([backend/app/agent_graph.py](backend/app/agent_graph.py) & [backend/app/agent.py](backend/app/agent.py))
- **Zero extra LLM calls:** Deterministic `route_turn_capability()` classifies turns into `discovery_recommendation` (5 tools), `cart_management` (7 tools), `order_tracking` (3 tools), or `general_concierge` (all 9 safe tools) — cutting tool schema prompt size by 12.6%–82.5% while **never** including `place_order`.
- **Context engineering:** Compact rolling 10-message window (older assistant turns condensed), compact numbered **Previously Displayed Options** list (`#1..#6`) for multi-turn references (*"add the second option instead"*, *"swap that for something less spicy"*, *"same restaurant se kuch cheaper"*), and compact LLM tool-result projection (`compact_tool_result_for_llm`, reducing search/menu tool payloads by 54.9%–66.8%).
- **Parallel reads / sequential mutations:** Inside `execute_tools_node`, independent read-only tools (`search_restaurants`, `get_menu`, `view_cart`, `track_order`) run concurrently via `asyncio.gather`, while mutations (`add_to_cart`, `update_cart_item`, `remove_from_cart`, `preview_order`, `cancel_order`) run strictly sequentially with duplicate-mutation guards and transaction commits.
- **Deterministic self-verification (`self_verify_node`):** Verifies the final response against real DB state — catching and annotating hallucinated order placement claims when 0 orders exist in DB and flagging fabricated `ORD-` or `D####` identifiers.

---

## 5. Read-Only Catalogue Caching ([backend/app/cache.py](backend/app/cache.py))

- Two thread-safe TTL+LRU caches:
  1. `catalogue_city_cache` & `catalogue_restaurant_cache` (120s TTL): immutable DTO snapshots per city/restaurant (raw `description` omitted even from cache DTOs).
  2. `read_query_cache` (60s TTL): policy-fingerprinted `search_restaurants` and `get_menu` responses keyed by `(generation, city, rounded_lat, rounded_lng, diet, sorted_allergens, effective_budget, remaining_budget, max_eta, query_params)`.
- Disabled automatically when `now_utc` is overridden or `ENFORCE_OPEN_HOURS=true`.
- **Strict non-caching invariant:** Never caches authentication, user profiles, active carts, chat restrictions, confirmation tokens, order previews, or order placement/cancellation decisions.
- Measured local PostgreSQL speedup (`scripts/benchmark_engine.py`): **17.00 ms → 2.21 ms (7.7× faster)** at **75.76% cache hit rate**.

---

## 6. SafeCart & Persisted Chat Restrictions

Implemented in [backend/app/policies.py](backend/app/policies.py) and [backend/app/commerce.py](backend/app/commerce.py):

- **Diet intersection:** `veg={veg}`, `jain={veg + jain_friendly}`, `eggetarian={veg, egg}`, `nonveg={veg, egg, nonveg}`. Tool filters and session overrides intersect with profile rules (tighten-only).
- **Allergen union & Hinglish aliases:** 7 canonical dataset allergens (`dairy, egg, gluten, peanut, shellfish, soy, tree_nut`) with English & Hinglish normalization (`moongfali`/`groundnut`, `kaju`/`badam`, `doodh`/`paneer`, `prawns`/`jhinga`, `anda`, `wheat`/`maida`, `soya`).
- **Database persistence before LLM execution:** `extract_user_constraints` parses only trusted user-originated text; `apply_chat_restrictions` persists newly declared allergies durably on both `profiles.allergens` and `carts.restrictions`, and tighter budget/ETA/diet caps on `carts.restrictions`, incrementing versions and invalidating stale previews. External MCP clients immediately enforce these exact DB rows.
- **Server-calculated pricing & closed enforcement:** Client-supplied prices are ignored; `is_open=false` restaurants are always blocked.

---

## 7. ConfirmLock, Atomic Placement, Idempotency & Yes Gate

- **ConfirmLock (`preview_order_service` → `place_order_service`):**
  - Validates full cart under row lock, supersedes prior previews, computes canonical SHA-256 `snapshot_hash` (user, cart/profile versions, items, unit prices, quantities, total, address, active constraints), and issues a 192-bit random `confirmation_id` expiring in 5 minutes.
  - Placement acquires PostgreSQL `SELECT ... FOR UPDATE` locks on `Confirmation`, `Profile`, and `Cart`, verifies ownership, expiry, version match, live snapshot hash, SafeCart rules, and `acknowledge_high_value=True` strictly when `total > ₹2,000` (exact ₹2,000 does not trigger high-value ack).
  - Atomically inserts `Order` (backed by UNIQUE `orders.confirmation_id`), marks `Confirmation.consumed_at`, clears cart items, and resets cart-scoped temporary caps (preserving durable profile allergies).
  - **Idempotent recovery:** Concurrent duplicate clicks or post-timeout retries with the same owner's already-consumed `confirmation_id` return the existing order (`idempotent_replay=True`) instead of creating a duplicate (verified by 4-thread PostgreSQL concurrency test).
- **Genie Yes Gate (`approve_confirmation_action` & `classify_yes_gate_message`):**
  - `place_order` is absent from `GENIE_ALLOWED_TOOL_NAMES` (both schema and runtime check `FORBIDDEN_MODEL_TOOL`).
  - Only explicit UI clicks on non-stale, unexpired `OrderPreviewCard`s (`POST /api/orders/approve`) or strict post-preview affirmative messages (`classify_yes_gate_message`, rejecting quotes, negations, questions, digits, and edits like `"Yes, but make it two"`) invoke order placement.
  - Orders `> ₹2,000` require two distinct approvals (`high_value_first_confirmed_at` recorded on step 1; `acknowledge_high_value=True` passed only on step 2).

---

## 8. Near-Miss Intelligence & Prompt-Injection Trust Boundary

- **Near-miss explainer:** Tracks query-matched safety blocks separately from global city counts so nonexistent venues (e.g., `"Spice House 7"`) report `NOT_FOUND`, closed matching venues report `CLOSED_RESTAURANT`, allergy/diet conflicts report exact `ALLERGEN_CONFLICT`/`DIET_CONFLICT`, and budget/ETA blocks report exact closest safe total or ETA — always proposing only strictly diet/allergen/city/open-safe alternatives.
- **Prompt-injection boundary:** All 8 malicious restaurant descriptions (`R007, R023, R041, R058, R077, R096, R111, R118`) remain unmodified in PostgreSQL for dataset fidelity but are excluded from cache DTOs, MCP tool responses, prompts, and UI. Even if untrusted text ever entered context, `place_order` is unavailable to the model and SafeCart validates every mutation deterministically.

---

## 9. Order Lifecycle & Live SSE Tracking

- State derived deterministically from persisted `orders.placed_at` and `simulation_duration_seconds` (300s): `0s PLACED → 15s ACCEPTED → 45s PREPARING → 180s OUT_FOR_DELIVERY → 300s DELIVERED`. Survives restarts with zero volatile timers.
- Cancellation allowed strictly in `PLACED` or `ACCEPTED` (terminal once `CANCELLED`).
- Frontend maintains a single centralized `EventSource` stream per active order (`GET /api/orders/{order_id}/stream`, with `X-Accel-Buffering: no` and `Cache-Control: no-cache` headers for reverse-proxy compatibility).

---

## 10. Key Engineering Trade-Offs

- **Why a single bounded LangGraph loop instead of a multi-agent swarm or separate intent-extraction LLM?** Every extra LLM call adds latency, cost, and failure modes. Deterministic routing + a single bounded LangGraph loop delivers specialized tool selection and parallel read execution at zero extra LLM cost while keeping safety 100% deterministic in Python/PostgreSQL.
- **Why structured PostgreSQL + TTL cache instead of a vector database?** A 3,000-dish relational catalogue with hard dietary, allergen, budget, ETA, and open-status predicates requires exact filtering, not approximate vector similarity. Structured filtering + policy-fingerprinted caching runs in ~2.2 ms with zero false-safe allergen matches.
- **Why safety is completely independent of the LLM:** LLMs are probabilistic and vulnerable to prompt injection or provider switches. Enforcing SafeCart and ConfirmLock in shared server code guarantees identical safety across Gemini, OpenRouter, Groq, OpenAI, Ollama, and direct external MCP clients.
- **Why confirmations expire (5 min) and reject stale cart/profile versions:** Prevents stale price, address, or newly added allergy conflicts from slipping into an old approval.
- **Why external MCP human-consent differs from Genie:** External hosts call `place_order` directly per competition contract; server code validates preview integrity and `acknowledge_high_value`, while human UI consent remains a host responsibility.
- **Why `ENFORCE_OPEN_HOURS` defaults to `false`:** Static `is_open=false` is always enforced; real-time IST clock enforcement is implemented and unit-tested (`test_open_hours_including_overnight_ist`) but disabled by default so evaluation works deterministically at any hour of the day.
