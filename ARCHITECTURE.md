# Twiggy Genie V1.1 — Architecture

> **Core Principle:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie is an AI-native food commerce platform serving both its own Next.js web workspace and external MCP-compatible AI assistants through a single deterministic, PostgreSQL-backed policy, commerce, and personalization engine.

---

## 1. System Architecture

```mermaid
flowchart TD
    U["Next.js 15 Workspace (RichText, Comparison, Safety Modal, Usual)"] -->|Bearer JWT + SSE| API["FastAPI API + Rate Limit + Security Headers + Turn Dedup"]
    API --> GATE["Deterministic Yes Gate (2-Step >₹2,000)"]
    API --> EXT["Deterministic Chat Restriction Extractor"]
    API --> PREF["PostgreSQL Soft Preference Memory (Usual / Clearable)"]
    API --> GRAPH["Lightweight LangGraph StateGraph (Zero Extra LLM Calls)"]
    GRAPH -->|"Capability Router + Safe 9-Tool Subset (NO place_order)"| LLM["Provider-Independent LLM + Circuit Breaker + Retry/Fallback"]
    GRAPH -->|"Parallel Reads / Sequential Mutations + Fallback Reconcile"| MCP["Official FastMCP Server (/mcp, 10 tools)"]
    GRAPH --> VERIFY["Deterministic Grounding Self-Verifier"]
    GATE -->|"Verified User Consent ONLY"| SVC["Shared Commerce, SafeCart & ConfirmLock Services"]
    EXT --> SVC
    PREF --> SVC
    X["External MCP Host / Inspector"] -->|Streamable HTTP + Bearer JWT| MCP
    MCP --> SVC
    SVC <-->|"Read-Only 6-Dimension Policy-Fingerprinted TTL+LRU Cache"| CACHE[(Catalogue & Query Cache)]
    SVC --> PG[(PostgreSQL 16 + Alembic 0001/0002)]
    SVC --> SIM["Timestamp-Based 5-Min Order Simulator"]
    API -->|Single Centralized SSE Stream| U
```

All commerce reads and mutations — whether initiated by Genie web chat, direct web cart/reorder controls, or an external MCP client at `/mcp` — execute through the exact same deterministic services in [backend/app/commerce.py](backend/app/commerce.py) and [backend/app/policies.py](backend/app/policies.py).

---

## 2. Relational Data Model & Indexes

Defined in [backend/app/models.py](backend/app/models.py) and migrated via [0001_initial.py](migrations/versions/0001_initial.py) and [0002_v1_1_preferences_and_indexes.py](migrations/versions/0002_v1_1_preferences_and_indexes.py):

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

| Table | Key Columns, Indexes & Invariants |
|---|---|
| `users` | `id` (UUID), unique lowercase `email`, Argon2id `password_hash` (nullable for evaluator accounts), `is_evaluator` |
| `profiles` | `user_id` PK/FK, `city`, `address`, `lat`, `lng`, `diet`, `allergens` (JSON), `default_budget`, monotonic `version`, **`preferences_cleared_at`** (nullable timestamp for user-controlled personalization reset without deleting receipts) |
| `restaurants` | Exact original ID (`R001`–`R120`), `name`, `city`, `cuisine`, `description` (raw untrusted text — never exposed to tools/prompts/cache), `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`; index `ix_restaurants_city_open_cuisine` |
| `dishes` | Exact original ID (`D0001`–`D3000`), `restaurant_id` FK, `name`, `veg_type`, `jain_friendly`, `spice_level` (1–5), `allergens` (JSON), `price` (INR), `prep_minutes`, `rating`; composite index `ix_dishes_restaurant_veg_price` |
| `carts` & `cart_items` | One active cart per user (`user_id` UNIQUE), nullable `restaurant_id` (single-restaurant invariant), `version`, `restrictions` JSON (persisted chat constraints); `cart_items` unique `(cart_id, dish_id)`, bounded quantity (1–50) |
| `confirmations` | Cryptographically random `id` (`conf_<192-bit>`), `user_id`, `cart_id`, `cart_version`, `profile_version`, SHA-256 `snapshot_hash`, `snapshot_json`, `total_amount`, `requires_high_value_ack`, `high_value_first_confirmed_at`, `expires_at` (5 min), `consumed_at`, `invalidated_at`, unique `order_id`; composite index `ix_confirmations_cart_active` |
| `orders` & `order_items` | `id` (`ORD-...`), `user_id`, **UNIQUE** `confirmation_id` FK, immutable `order_items` snapshot, `placed_at`, `cancelled_at`, `simulation_duration_seconds`; composite index `ix_orders_user_placed` |
| `conversations` & `chat_messages` | User-scoped multi-turn transcript, displayed-dish metadata (for `#1..#6` contextual references & refresh restoration), `pending_confirmation_id`; composite index `ix_chat_messages_conv_id` |
| `revoked_tokens` | Revoked JWT `jti` entries enforced on both REST and `/mcp` |

---

## 3. Provider-Independent LLM, Circuit Breaker & Fault Tolerance

Implemented in [backend/app/llm_provider.py](backend/app/llm_provider.py) and [backend/app/agent.py](backend/app/agent.py):

- **Unified Adapter:** Supports `gemini` (native `google-genai`), `openrouter`, `groq`, `openai`, `ollama`, and custom `openai_compatible` endpoints via env vars alone.
- **Error Normalization & Secret Redaction:** Classifies `AUTH_ERROR`, `RATE_LIMIT`, `TIMEOUT`, `CIRCUIT_OPEN`, `UNSUPPORTED_TOOLS`, `UPSTREAM_ERROR`, `CONFIG_ERROR`; redacts any key/bearer substrings (`sanitize_error_text`).
- **Bounded Retries + `Retry-After`:** Exponential backoff with jitter on retryable transient errors (`429`, `5xx`, timeout, connection); honors HTTP `Retry-After` capped at 5s.
- **Per-Provider Circuit Breaker (`ProviderCircuitBreaker`):** Trips to `OPEN` after 4 consecutive transient failures on a `(provider, model)` key for a 30s cooldown, routing directly to fallback if enabled or failing fast cleanly; transitions to `HALF_OPEN` after cooldown.
- **Malformed Tool Argument Recovery (`_parse_tool_arguments` + `_coerce_tool_arg_types`):** Strips markdown JSON fences, coerces stringified ints/floats (`"2"` → `2`) and comma-separated allergen strings into lists, and fails gracefully on unparseable payloads.
- **Duplicate Request & Mid-Turn Fallback Protection:** 3-second in-flight turn deduplication prevents double-click/concurrent-tab duplicate turns; `seen_calls` + DB state reconciliation on mid-turn fallback guarantees cart mutations are never blindly repeated.

---

## 4. Lightweight LangGraph Orchestrator & Retrieval

Implemented in [backend/app/agent_graph.py](backend/app/agent_graph.py), [backend/app/agent.py](backend/app/agent.py), and [backend/app/commerce.py](backend/app/commerce.py):

- **Zero extra LLM calls:** Deterministic `route_turn_capability()` selects `discovery_recommendation` (5 tools), `cart_management` (7 tools), `order_tracking` (3 tools), or `general_concierge` (all 9 safe tools — NEVER `place_order`).
- **Smart Retrieval (`_query_match_score`):** Filters dietary/allergen stopwords (`gluten`, `free`, `dairy`, `soy`, etc.), normalizes culinary/Hinglish aliases (`dessert`/`meetha` → `Desserts`, `chaat` → `Street Food`), and requires exact token+number matches for numbered restaurant queries (`Spice House 7` → `NOT_FOUND`).
- **Context & Payload Engineering:** Compact 10-message rolling window, numbered `#1..#6` previously displayed options for contextual follow-ups (`"the second one"`, `"make it two"`, `"something cheaper"`), and compact tool-result projection (`-66.6%` search chars, `-75.6%` menu chars).
- **Parallel Reads / Sequential Mutations:** Read-only tools (`search_restaurants`, `get_menu`, `view_cart`, `track_order`) run via `asyncio.gather`; mutations run strictly sequentially with commit barriers and duplicate-mutation guards.
- **Deterministic Self-Verification (`verify_grounded_response`):** Flags hallucinated order placements and unverified `ORD-`/`D####` identifiers against real PostgreSQL state.

---

## 5. PostgreSQL-Backed Preference Memory ("Genie Remembers Your Usual")

Implemented in [backend/app/preferences.py](backend/app/preferences.py) (`GET /api/profile/preferences`, `POST /api/profile/preferences/clear`):

- Aggregates directly from the user's non-cancelled `orders` + `order_items` placed after `profile.preferences_cleared_at` (zero vector DB, zero extra service).
- Computes frequently ordered dishes, favourite restaurants/cuisines, preferred spice level, typical/average spend, and top 3 currently-safe reorder suggestions.
- **Strict soft-preference safety:** Every candidate dish is re-validated live against the user's current `EffectivePolicy` (city, open status, diet, Jain, excluded allergens, budget, ETA). If a user adds a new allergy (e.g., `dairy`), previously ordered dairy dishes are immediately flagged `currently_safe=False` (`ALLERGEN_CONFLICT`) and excluded from reorder suggestions.
- **User-controlled clear:** `POST /api/profile/preferences/clear` sets `profile.preferences_cleared_at = utcnow()`, resetting learned taste history while preserving order receipts and permanent profile allergies.

---

## 6. Policy-Fingerprinted Read-Only Caching ([backend/app/cache.py](backend/app/cache.py))

- `catalogue_city_cache` & `catalogue_restaurant_cache` (120s TTL): immutable DTOs per city/restaurant (raw `description` omitted even from cache DTOs).
- `read_query_cache` (60s TTL): policy-fingerprinted `search_restaurants` & `get_menu` responses keyed by `(generation, city, rounded_lat, rounded_lng, diet, sorted_allergens, effective_budget, remaining_budget, has_cart_items, max_eta, query_params)`.
- **Six-dimension isolation audited & verified:** Diet changes, allergen changes, city changes, budget changes, chat restriction updates, and restaurant availability changes (`invalidate_catalogue_caches()`, while all cart/order mutations query PostgreSQL directly without cache).
- **Strict non-caching invariant:** Never caches authentication, profiles, carts, confirmations, authorization decisions, or orders.

---

## 7. Security & Safety Invariants (Adversarially Verified)

1. **Genie model never places orders or sets `acknowledge_high_value`:** Excluded from `GENIE_ALLOWED_TOOL_NAMES` (schema + runtime `FORBIDDEN_MODEL_TOOL`). Only deterministic `approve_confirmation_action` invokes `place_order_service` after real user consent (2 distinct steps for `> ₹2,000`; exact `₹2,000` allowed in 1 step).
2. **DB-persisted chat restrictions enforced across MCP:** Allergies persist durably on `profiles.allergens` + `carts.restrictions`; budget/ETA/diet caps persist on `carts.restrictions`, immediately enforced by independent `/mcp` calls.
3. **Permanent dietary & allergen rules cannot be weakened:** `compute_effective_policy` intersects diets and unions allergens; tool filters can only tighten.
4. **ConfirmLock atomic placement:** 192-bit random `confirmation_id`, 5-min TTL, SHA-256 snapshot hash, `SELECT ... FOR UPDATE` row locks, `UNIQUE(orders.confirmation_id)`, and idempotent replay recovery (4-thread concurrency = strictly 1 order).
5. **Prompt-injection & XSS boundary:** All 8 malicious restaurant descriptions (`R007, R023, R041, R058, R077, R096, R111, R118`) remain untouched in DB for dataset fidelity but are excluded from cache, MCP, prompts, and UI; frontend `<RichText>` produces pure React elements with zero `dangerouslySetInnerHTML`.
6. **Public abuse protection:** Sliding-window rate limiting on `/api/eval/token`, `/api/auth/*`, `/api/chat`, and `/api/safety-demos/*`, plus `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy` headers.
