# Twiggy Genie V2.0 — Architecture

> **Core Principle:** *Sophisticated intelligence underneath. Effortless simplicity on the surface.*  
> **Safety Law:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie V2.0 serves both its own installable Next.js 15 PWA workspace and external MCP-compatible AI assistants through a single deterministic, PostgreSQL-backed commerce, optimization, counterfactual, and policy engine.

---

## 1. System Architecture

```mermaid
flowchart TD
    U["Next.js 15 PWA (Meal Plans, What-If, Receipts, Group Dining, Voice)"] -->|Bearer JWT + Idempotency-Key + SSE| API["FastAPI API + X-Request-ID + Rate Limit + Security Headers"]
    API --> GATE["Deterministic Yes Gate (2-Step >₹2,000 + Failed-Mod Invalidation)"]
    API --> EXT["Deterministic English/Hinglish Restriction Extractor"]
    API --> EXP["Genie Express (0-LLM Conservative Fast Paths)"]
    EXP --> OPT["Genie Optimizer & Smart Combo Builder (Bounded Combinatorial Solver)"]
    EXP --> WI["Genie What-If Engine (Minimal Safe Counterfactuals)"]
    API --> GRAPH["Lightweight LangGraph StateGraph (Zero Extra LLM Calls)"]
    GRAPH -->|"Capability Router + Safe 9-Tool Subset (NO place_order)"| LLM["6-Provider LLM + Circuit Breaker + Retry/Fallback"]
    GRAPH -->|"Parallel Reads / Sequential Mutations"| MCP["Official FastMCP Server (/mcp: 10 Tools + 5 MCP Apps UI Resources)"]
    GRAPH --> VERIFY["Deterministic Grounding Self-Verifier"]
    GATE -->|"Verified User Consent ONLY"| SVC["Shared Commerce, SafeCart, ConfirmLock, Receipts & Groups"]
    EXT --> SVC
    OPT --> SVC
    WI --> SVC
    X["External MCP Host / Inspector"] -->|Streamable HTTP + Bearer JWT| MCP
    MCP --> SVC
    SVC <-->|"Read-Only Policy-Fingerprinted TTL+LRU Cache"| CACHE[(Catalogue & Query Cache)]
    SVC --> PG[(PostgreSQL 16 + Alembic 0001..0003)]
    SVC --> SIM["Timestamp-Based 5-Min Order Simulator"]
```

---

## 2. Relational Data Model & Migrations (`0001` → `0003`)

Defined in [backend/app/models.py](backend/app/models.py) and migrated via Alembic `0001_initial`, `0002_v1_1_prefs_indexes`, and [0003_v2_0_intelligence_and_groups.py](migrations/versions/0003_v2_0_intelligence_and_groups.py):

```mermaid
erDiagram
    users ||--|| profiles : has
    users ||--|| carts : owns
    users ||--o{ orders : places
    users ||--o{ conversations : starts
    users ||--o{ idempotency_keys : tracks
    restaurants ||--o{ dishes : serves
    carts ||--o{ cart_items : contains
    carts ||--o{ confirmations : previews
    confirmations ||--o| orders : authorizes
    orders ||--o{ order_items : snapshots
    conversations ||--o{ chat_messages : stores
    group_sessions ||--o{ group_members : includes
    group_sessions ||--o{ group_cart_items : collects
```

Key V2.0 persistence additions:
- `profiles.personalization_enabled` (boolean): allows pausing personalization without deleting order receipts or durable allergies.
- `orders.decision_receipt_json` (JSON): persists actual validated checks (`user_profile_check`, `dietary_check`, `allergen_check`, `budget_check`, `availability_check`, `cart_snapshot_check`, `confirmation_check`, `high_value_check`, `transaction_check`) recorded atomically at order creation.
- `idempotency_keys`: per-user request-level idempotency `(id, user_id, endpoint, request_hash, response_json, expires_at)` protecting cart mutations, batch plan applies, and order approvals against double-clicks, retries, and payload conflicts.
- `group_sessions`, `group_members`, `group_cart_items`: single-restaurant group dining with expiring revocable invites, host-controlled budget cap, privacy-safe member isolation, and version-bound host ConfirmLock previews.

---

## 3. Flagship Intelligence Engines

### 3.1 Genie Optimizer & Smart Combo Builder ([backend/app/optimizer.py](backend/app/optimizer.py))
- Strictly separates **hard constraints** (authenticated diet, allergens, budget, open restaurant, ETA cap, per-diner constraints, strictest diet-intersection + allergen-union for shared dishes) from **soft objectives** (rating, value-per-rupee, speed, course variety, preferred cuisine, spice preference, safe usuals).
- Bounded combinatorial solver prioritizes same-restaurant combinations for realistic ETA and single-restaurant SafeCart compliance across 7 modes (`best_value`, `fastest`, `top_rated`, `complete_meal`, `preferred_cuisine`, `spice_lover`, `my_usual`) plus soft IST meal-period context.
- **Atomic Batch Cart Application (`apply_meal_plan_to_cart_service`):** validates all items, restaurant availability, diet/allergens, budget, and ETA before writing; rolls back cleanly on any failure so the user's original valid cart is never corrupted.

### 3.2 Genie What-If Counterfactual Engine ([backend/app/what_if.py](backend/app/what_if.py))
- Triggered automatically when exact search or meal planning finds 0 feasible matches (and via `POST /api/what-if`).
- Computes up to 3 minimal, actionable, relaxable counterfactuals (`ETA_RELAX`, `BUDGET_RELAX`, `QUANTITY_RELAX`, `SPICE_RELAX`, `CUISINE_RELAX`) using actual catalogue results.
- **Hard invariant:** NEVER suggests relaxing `diet`, `jain`, `allergens`, `city`, `is_open`, or auth boundaries. Every adjustment executes ONLY after explicit user authorization.

### 3.3 Genie Express ([backend/app/express.py](backend/app/express.py))
- Conservative, strictly anchored deterministic fast paths for unambiguous operations (`view_cart`, `show_profile`, `track_order`, `order_history`, `show_usual`, explicit multi-diner `meal_planning`) executing in **15–60ms with 0 LLM tokens**.
- Any ambiguity, compound clause, or negation immediately falls through to the LangGraph LLM agent. Never used for order placement authorization (reserved exclusively for the strict Yes Gate).

### 3.4 Failed Cart Modification Safety Invalidation ([backend/app/agent.py](backend/app/agent.py))
- If a user previews a cart and subsequently requests a modification (`add_to_cart`, `update_cart_item`, `remove_from_cart`) that is rejected by SafeCart (e.g., `BUDGET_EXCEEDED`), Genie deterministically invalidates the prior `Confirmation`, clears `conv.pending_confirmation_id`, and explicitly informs the user that the cart remains unchanged and a fresh preview is required. A subsequent `"Yes"` can never silently place an older preview.

---

## 4. MCP Interoperability & Real MCP Apps ([backend/app/mcp_server.py](backend/app/mcp_server.py))

- Exact `/mcp` Streamable HTTP route (`ExactPathASGIRoute`, no trailing-slash redirects) protected by `MCPBearerAuthASGI`.
- Exact 10 approved tools preserved without schema breakage; `GENIE_ALLOWED_TOOL_NAMES` (9 tools) excludes `place_order` and `acknowledge_high_value`.
- **5 Real MCP Apps UI Resources** (`ui://twiggy-genie/recommendations`, `meal-plan`, `cart`, `preview`, `tracking`) served as `text/html;profile=mcp-app` with strict empty CSP (`connectDomains: []`, `resourceDomains: []`), zero credentials, and host-mediated `ui/notifications/tool-result` rendering. Tools continue returning complete structured JSON for hosts without UI support.
- **Genie Connect (`/api/mcp/tokens`, `/revoke`, `/test-connection`):** lets authenticated users mint revocable personal bearer tokens (masked in UI, never placed in URLs) and test live MCP connectivity.

---

## 5. Caching, Fuzzy Retrieval, Location & Recovery

- **Read-Only Policy-Fingerprinted Cache ([backend/app/cache.py](backend/app/cache.py)):** keys include `(generation, city, lat, lng, diet, sorted_allergens, effective_budget, remaining_budget, has_cart_items, max_eta, query, cuisine, sort_by, ...)`. Never caches auth, profiles, carts, confirmations, or orders.
- **Fuzzy Hinglish Search ([backend/app/commerce.py](backend/app/commerce.py)):** culinary synonym dictionary (`biriyani`, `panir`, `dhosa`, `parota`, `idly`, `daal`, `chawal`, `meetha`) + bounded 1-edit Levenshtein matching for tokens ≥ 5 chars while preserving strict exact numeric venue protection (`Spice House 7` → `NOT_FOUND`).
- **Genie Compass:** saved address, curated city neighborhood presets, explicit one-time browser geolocation (never continuously tracked; coordinates never logged or leaked in tool traces), distance-sorted `/api/restaurants/nearby`, and automatic preview invalidation on location change.
- **PWA Safety (`web/public/sw.js`):** minimal shell service worker caches only static manifest/icon assets and strictly bypasses `/api/*`, `/mcp`, `/health`, and any `Authorization`-bearing requests; offline banner blocks false placement claims and reconciles DB state automatically on reconnect.
