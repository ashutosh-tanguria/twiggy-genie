# Twiggy Genie V3.0.1 — Architecture

> **Governing Principle:** *Advanced intelligence underneath. Effortless simplicity on the surface.*  
> **Safety Law:** *The AI recommends. The backend enforces. The user authorizes.*

Twiggy Genie V3.0.1 is a modular monolith serving both an installable Next.js 15 PWA and external MCP-compatible AI assistants through a single deterministic, PostgreSQL-backed commerce, Pareto optimization, counterfactual, trust, rescue, and policy engine.

---

## 1. System Architecture

```mermaid
flowchart TD
    U["Next.js 15 PWA (Chat, Cart, Food Passport, Autopilot, Group Dining, Voice)"] -->|Bearer JWT + Idempotency-Key + SSE| API["FastAPI + Security Headers + OTel Telemetry + /healthz /readyz"]
    API --> GATE["Deterministic Yes Gate (EN/Hinglish/Hindi + 2-Step >₹2,000)"]
    API --> EXT["Deterministic Restriction Extractor (EN/Hinglish/Hindi)"]
    API --> EXP["Genie Express (0-LLM Fast Paths)"]
    EXP --> NEG["Genie Negotiator (Pareto-Frontier Multi-Objective Optimizer)"]
    EXP --> WI["Advanced What-If Engine (Minimal Safe Counterfactuals)"]
    API --> GRAPH["Lightweight LangGraph StateGraph (Zero Extra LLM Calls)"]
    GRAPH -->|"Safe 9-Tool Subset (NO place_order)"| LLM["6-Provider LLM + Circuit Breaker + Fallback"]
    GRAPH --> MCP["FastMCP (/mcp: 10 Tools + Scoped Auth + 5 MCP Apps UI Resources)"]
    X["External MCP Host / Inspector"] -->|Streamable HTTP + Scoped Bearer JWT| MCP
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

- **Core Commerce & Auth:** `users`, `profiles` (extended with `preferred_cuisines`, `preferred_spice_level`, `delivery_notes`, `household_preferences`, `passport_version`), `restaurants`, `dishes`, `carts`, `cart_items`, `confirmations`, `orders` (with `decision_receipt_json`), `order_items`, `conversations`, `chat_messages`, `revoked_tokens`.
- **Reliability & Group Dining:** `idempotency_keys`, `group_sessions`, `group_members`, `group_cart_items`.
- **V3.0 Production Tables:**
  - `food_passport_snapshots`: versioned snapshots on every explicit update or JSON import.
  - `saved_meal_plans`: Genie Autopilot recurring meal plans (`auto_order_enabled` strictly `false` in service layer).
  - `mcp_access_tokens`: metadata-only audit trail for scoped personal MCP credentials (`jti`, `label`, `token_prefix`, `scopes_json`, `expires_at`, `revoked_at`, `last_used_at`; raw JWT never stored).
  - `recovery_events`: Genie Rescue durable state-machine records (`DETECTED` → `RECONCILED` → `RECOVERABLE` | `BLOCKED` → `USER_REVIEW` → `COMPLETED`).

---

## 3. V3.0 Core Intelligence & Safety Modules

### 3.1 Genie Food Passport ([backend/app/food_passport.py](backend/app/food_passport.py))
- Separates 4 distinct layers: (1) Hard Safety Restrictions (permanent diet & allergens), (2) Explicit Session Constraints (DB-persisted on cart), (3) Learned Soft Preferences (user-controllable), (4) Contextual Recommendations (IST meal period).
- Detects cross-layer tensions (`CUISINE_ALLERGEN_TENSION`, `SESSION_DIET_IGNORED`, `HOUSEHOLD_DIET_TENSION`).
- Safe JSON export strictly strips street address, GPS coordinates, email, user ID, tokens, and credentials.
- Safe JSON import validates schema, rejects smuggled sensitive fields, unions allergens, and intersects diets so existing safety protections are never silently weakened.

### 3.2 Genie Negotiator ([backend/app/optimizer.py](backend/app/optimizer.py))
- Satisfies all hard constraints first (authenticated diet, allergens, budget, open restaurant, ETA cap, multi-diner rules).
- Extracts the exact **Pareto frontier** across `(total_amount, eta_minutes, -avg_rating, -course_variety)` and selects up to 3 distinct non-dominated plans (*Best Value*, *Fastest Delivery*, *Best Rated / Balanced Choice*).
- Computes verified catalogue-only trade-offs (e.g., `"Save ₹45 by accepting an additional 6 minutes of estimated delivery time"`). Never invents discounts, fees, or nutritional values.

### 3.3 Genie Trust ([backend/app/trust.py](backend/app/trust.py))
- Evaluates dish metadata provenance (`catalogue_declared`, `merchant_verified`, `unknown`, `conflicting`) without mutating dataset records.
- Fails safely (`safe_to_order=False`) when allergen metadata is missing/null, when an untracked user allergen is declared, or when a dish name conflicts with omitted declared allergens relevant to the user.

### 3.4 Genie Rescue ([backend/app/recovery.py](backend/app/recovery.py))
- Unifies PostgreSQL request-level `Idempotency-Key` protection with authoritative state reconciliation (`POST /api/rescue/reconcile`).
- Detects restaurant closure, price drift, cart/profile version skew, confirmation expiry, and group preview staleness; invalidates affected confirmations, generates safe replacements via the optimizer, and requires fresh user authorization before any placement.

### 3.5 Genie Secure Connect & Scoped MCP ([backend/app/auth.py](backend/app/auth.py), [backend/app/mcp_server.py](backend/app/mcp_server.py))
- Enforces least-privilege scopes (`catalogue:read`, `cart:read`, `cart:write`, `orders:preview`, `orders:place`, `orders:track`, `orders:cancel`) per MCP tool via `mcp_current_scopes` ContextVar, rejects invalid/empty scope lists (`422`), and blocks personal MCP tokens from accessing REST/SSE endpoints (`403 MCP_TOKEN_REST_FORBIDDEN`) so read-only MCP tokens can never escalate privileges via REST.
- Evaluator tokens (`POST /api/eval/token`) and standard access tokens preserve full backward-compatible 10-tool access; Genie's own LLM loop continues to exclude `place_order` and `acknowledge_high_value` completely.

### 3.6 Commercial Provider Isolation, Concurrency & Observability ([backend/app/providers.py](backend/app/providers.py), [backend/app/observability.py](backend/app/observability.py), [backend/app/db.py](backend/app/db.py))
- `CommerceProvider` Protocol keeps `SeededSimulationProvider` isolated from future commercial slots; `POST /api/eval/token` is unconditionally bound to `SIMULATION`.
- PostgreSQL connection pool (`pool_size=20`, `max_overflow=30`) pairs with immediate read-only auth connection release (`db.commit()` with `expire_on_commit=False`), short-lived per-tick SSE sessions, `FOR UPDATE` row locking with clean rollback on early rejection, and explicit `confirm_high_value_step=True` two-step approval on >₹2,000 individual and group orders.
- OpenTelemetry span instrumentation, redacted structured JSON logs, `/healthz`, `/readyz`, and operationally-authorized `/api/ops/metrics` (`X-Ops-Key` / `role="ops"`) expose operational health without leaking prompts, addresses, or credentials.
