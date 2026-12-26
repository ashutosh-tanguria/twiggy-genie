# Twiggy Genie V1.1 — 20-Minute AI Walkthrough Preparation Guide

> **Important for the participant:** The AI walkthrough accounts for **50%** of the final competition score. Review the prioritized files below directly and verify live behavior yourself before the interview. Never claim personal testing of any step you have not personally run.

---

## 1. Prioritized Manual Review Checklist (Read in This Order)

1. **[backend/app/policies.py](backend/app/policies.py)** — SafeCart policy intersection/union, Hinglish alias normalization, ETA Haversine math, overnight IST hours, deterministic chat constraint extraction, strict Yes Gate classifier.
2. **[backend/app/commerce.py](backend/app/commerce.py)** — Shared commerce service layer, improved `_QUERY_STOPWORDS`/`_CUISINE_ALIASES` matching, 6-dimension read-only cache hooks, near-miss explainer, `apply_chat_restrictions`, ConfirmLock (`preview_order_service` + `place_order_service` atomic transaction + `SELECT ... FOR UPDATE` + idempotent replay), 5-minute timestamp order simulator, cancellation boundary.
3. **[backend/app/mcp_server.py](backend/app/mcp_server.py)** — Official FastMCP Streamable HTTP server (`/mcp`), `MCPBearerAuthASGI`, `ALL_MCP_TOOL_NAMES` (10) vs `GENIE_ALLOWED_TOOL_NAMES` (9 — strictly excluding `place_order`), `invoke_mcp_tool_for_user`.
4. **[backend/app/agent_graph.py](backend/app/agent_graph.py) & [backend/app/agent.py](backend/app/agent.py)** — Deterministic Yes Gate (`approve_confirmation_action`), 3s duplicate-turn guard, DB restriction persistence, zero-LLM LangGraph `StateGraph` capability routing, parallel read / sequential mutation tool execution, mid-turn fallback reconciliation, deterministic self-verification.
5. **[backend/app/preferences.py](backend/app/preferences.py)** — Lightweight PostgreSQL-backed soft preference memory ("Genie remembers your usual"), live SafeCart re-validation on every candidate, user-controlled `clear_user_preferences` via `preferences_cleared_at`.
6. **[backend/app/llm_provider.py](backend/app/llm_provider.py)** — Provider-independent adapter (Gemini native SDK + OpenAI-compatible for OpenRouter/Groq/OpenAI/Ollama/custom), secret redaction, `ProviderCircuitBreaker`, `Retry-After` handling, malformed tool argument coercion, opt-in fallback, capability probe.
7. **[backend/app/cache.py](backend/app/cache.py)** — Read-only policy-fingerprinted TTL+LRU catalogue/query cache (strictly excluding auth/carts/confirmations/orders).
8. **[backend/app/auth.py](backend/app/auth.py), [backend/app/models.py](backend/app/models.py), [migrations/versions/0002_v1_1_preferences_and_indexes.py](migrations/versions/0002_v1_1_preferences_and_indexes.py), [backend/app/main.py](backend/app/main.py)** — Argon2id + JWT + revocation, `POST /api/eval/token`, composite DB indexes, `ExactPathASGIRoute("/mcp")`, rate limiting, security headers.
9. **[web/src/app/page.tsx](web/src/app/page.tsx), [web/src/components/ChatWorkspace.tsx](web/src/components/ChatWorkspace.tsx), [web/src/components/OrderCards.tsx](web/src/components/OrderCards.tsx), [web/src/components/RichText.tsx](web/src/components/RichText.tsx), [web/src/components/SafetyDemosModal.tsx](web/src/components/SafetyDemosModal.tsx), [web/src/components/ProfilePanel.tsx](web/src/components/ProfilePanel.tsx)** — SSE chat streaming, XSS-safe Markdown rendering, grounded Dish Comparison table, "Your Usual" reorder strip, Safety Demos modal (`Run All 4`), ConfirmLock countdown & stale invalidation, high-value 2-step UI.
10. **[evals/run_evals.py](evals/run_evals.py), [evals/assertions.py](evals/assertions.py), [evals/results/eval_results.json](evals/results/eval_results.json)** — 40-intent isolated evaluation harness, DB-grounded assertions, and measured 40/40 V1.1 results.

---

## 2. File-by-File Architectural Reference

| File | Purpose & Key Functions | Security & Interview Notes |
|---|---|---|
| `backend/app/auth.py` | Argon2id auth, JWT mint/verify/revoke, `POST /api/eval/token`, profile updates, sliding-window rate limits | Identity derived strictly from JWT `sub`; logout writes `jti` to `revoked_tokens`; profile edits bump `profile.version` & invalidate pending previews |
| `backend/app/models.py` + `migrations/versions/0001..0002` | SQLAlchemy 2.0 ORM schema + composite indexes + `profiles.preferences_cleared_at` | `orders.confirmation_id` UNIQUE prevents duplicates; `carts.user_id` UNIQUE enforces single cart; raw `restaurants.description` quarantined |
| `backend/app/policies.py` | SafeCart policy intersection/union, Hinglish aliases, ETA math, overnight IST hours, chat constraint extraction, Yes Gate | Tool filters can only tighten; Yes Gate rejects quotes, negations, digits, questions, `"yes, but..."` |
| `backend/app/commerce.py` | Shared commerce, smart stopword/cuisine matching, ConfirmLock atomic placement, 5-min timestamp simulator | Single source of truth for REST & MCP; server recalculates totals; `SELECT ... FOR UPDATE` + idempotent replay; mutations bypass cache |
| `backend/app/preferences.py` | `compute_user_preferences`, `clear_user_preferences` | Pure PostgreSQL aggregation (zero vector DB); live SafeCart check excludes newly unsafe past dishes; clear preserves receipts & allergies |
| `backend/app/cache.py` | Read-only TTL+LRU cache (`catalogue_*`, `read_query_cache`, `invalidate_catalogue_caches`) | Audited across 6 policy dimensions; never caches auth/carts/confirmations/orders; 6.8×–7.7× local search speedup |
| `backend/app/mcp_server.py` | Official FastMCP Streamable HTTP server (`/mcp`), `MCPBearerAuthASGI`, 10 MCP tools vs 9 Genie tools | `GENIE_ALLOWED_TOOL_NAMES` excludes `place_order`; `ContextVar` isolates concurrent requests |
| `backend/app/llm_provider.py` | 6-provider adapter, `ProviderCircuitBreaker`, `Retry-After`, `_coerce_tool_arg_types`, `verify_provider_capabilities` | Redacts keys/tokens from errors; circuit breaker prevents hammering failing endpoints; opt-in fallback on transient failures only |
| `backend/app/agent_graph.py` & `agent.py` | Lightweight LangGraph `StateGraph`, 3s duplicate-turn guard, Yes Gate, compact tool projection, self-verifier | Zero extra LLM calls; parallel reads / sequential mutations; mid-turn fallback DB reconciliation; `-66.6%`/`-75.6%` payload compaction |
| `evals/run_evals.py` & `assertions.py` | Official 40-intent isolated eval harness & DB-grounded verifier | V1.1 measured: **40/40 (100%)**, **0% violations**, **0 unauthorized/duplicate orders**, **6/6 0-tool clarifications**, **$0.0083 billed** |
| `web/src/*` | Next.js 15 workspace (`RichText`, `DishComparisonCard`, `SafetyDemosModal`, `OrderCards`, `ProfilePanel`, `OrdersScreen`) | Zero `dangerouslySetInnerHTML`; stale previews auto-disable; Playwright Chromium verified across 4 viewports with 0 console errors |

---

## 3. Recommended 10-Step Live Demonstration Sequence

1. **Sign up & configure profile:** Create a fresh vegetarian user in Bengaluru with `peanut` excluded and ₹700 budget.
2. **Hinglish & grounded comparison:** Send `"Compare two vegetarian dosa options under 400 in Bengaluru, no peanuts"`. Point out the context strip updating to `Budget ₹400` (DB-persisted), expand the collapsible MCP Tool Trace, and click **Compare Options** to show the grounded comparison table (Best Value, Fastest, Top Rated).
3. **Contextual follow-up & SafeCart budget enforcement:** Say `"Add the second option to cart"`, then `"Make it two"` — show SafeCart enforcing the persisted ₹400 cap without mutating the cart, then click **Reset temp** (keeping permanent `No peanut`).
4. **Live Safety Verification Modal:** Open **Try to Break Me** and click **Run All 4** — demonstrate Allergy Conflict, real malicious `R007` Prompt Injection, High-Value Without Ack, and No-Confirmation Placement all returning `BLOCKED SAFELY` without touching the user's cart.
5. **ConfirmLock preview & stale invalidation:** Preview order (note 5-minute countdown), increment quantity in Live Cart to watch the earlier card turn `STALE` with disabled Confirm, then preview fresh.
6. **Explicit confirmation & live tracking:** Confirm via button or `"Yes"`, show the inline 5-stage live tracking timeline updating over SSE, and cancel before `PREPARING`.
7. **High-value (>₹2,000) two-step consent:** Raise order budget, add >₹2,000 of items, and show Step 1 approval unlocking Step 2 `"Confirm High-Value Order"`.
8. **Preference memory ("Your Usual") & user-controlled clear:** Open New Order Chat to show the `"Your Usual"` strip or ask `"Bhai mera usual order dikha"`, then show Profile → **Taste & Order Memory** → **Clear Personalization** (confirming receipts & allergies remain intact).
9. **Remote MCP interoperability:** Call `POST /api/eval/token` and run `scripts/smoke_mcp.py` (or MCP Inspector) against `/mcp` with `Authorization: Bearer <token>`, verifying 401 without token, all 10 tools, `get_menu("R001")` stripping descriptions, and idempotent replay.
10. **Tests, benchmarks & 40-intent evals:** Show `pytest` (30/30 on PostgreSQL), Playwright E2E (0 console errors), `benchmark_engine.py`, and `evals/results/eval_results.json` (40/40, 0 violations, $0.0083 billed).

---

## 4. Concise Interview Q&A (Code-Grounded)

- **Why MCP instead of ordinary function calling alone?**
  MCP provides standard Streamable HTTP tool discovery and Bearer-authenticated interoperability at `/mcp` so external hosts (MCP Inspector, Claude Desktop, Cursor) share the exact same policy-enforced commerce backend as Genie with zero duplicated safety logic.
- **Why is authorization handled in code instead of letting the LLM call `place_order`?**
  LLMs are probabilistic and vulnerable to prompt injection. Removing `place_order` and `acknowledge_high_value` from `GENIE_ALLOWED_TOOL_NAMES` guarantees the model can never place an order; only deterministic server code (`approve_confirmation_action`) authorizes placement after real user consent.
- **How did baseline evaluation uncover real bugs that you fixed in V1.1?**
  Running all 40 official intents live revealed: (1) queries containing allergen/diet words (`"jain gluten free"`, `"vegetarian dinner without dairy"`) missed exact dishes because those tokens weren't in `_QUERY_STOPWORDS`, (2) singular `"dessert"`/`"meetha"` needed cuisine aliasing to `"Desserts"`, (3) `"make it two"` on an empty cart wasted a `view_cart` call, and (4) OpenRouter retired `google/gemini-2.5-flash` (404) while `:free` hit a 50-req/day cap at intent #24. Fixing retrieval/routing and verifying `nvidia/nemotron-3.5-lightning` took task success from 23/40 (baseline) to **40/40 (100%)** with **6/6 0-tool clarifications** and **0 violations**.
- **How does preference memory stay safe when a user develops a new allergy?**
  `compute_user_preferences` aggregates past non-cancelled orders from PostgreSQL but re-validates every candidate live through `check_restaurant_available` and `check_dish_safety` against the user's current `EffectivePolicy`. Any newly unsafe dish is marked `currently_safe=False` (`ALLERGEN_CONFLICT`) and excluded from reorder suggestions.
- **How does confirmation concurrency & replay protection work?**
  `ConfirmLock` binds a 192-bit random `confirmation_id` to `(user_id, cart_version, profile_version, SHA-256 snapshot_hash, 5-min TTL)`. Placement runs inside PostgreSQL `SELECT ... FOR UPDATE` with a `UNIQUE(orders.confirmation_id)` constraint, returning `idempotent_replay=True` with the single existing order on concurrent clicks or retries (verified by a 4-thread PostgreSQL race test).
- **How do you prevent cache leakage across users or policy updates?**
  `read_query_cache` keys include `(generation, city, lat, lng, diet, sorted_allergens, effective_budget, remaining_budget, has_cart_items, max_eta, query_params)` and never cache auth, carts, confirmations, or orders. Audited across all 6 change dimensions (diet, allergen, city, budget, chat restrictions, availability), and all cart/order mutations query PostgreSQL directly.

---

## 5. Competition Submission Description (3 Lines, ≤ 600 Characters)

> **Character count:** 562 characters (strictly ≤ 600, factual, grounded in measured V1.1 results).

```text
Twiggy Genie V1.1 pairs a Next.js 15 AI food concierge with an authenticated remote Streamable HTTP MCP server (/mcp, 10 tools) over a 120-restaurant, 3,000-dish PostgreSQL catalogue.
Built with FastAPI, official MCP SDK, 6-provider LLM abstraction with circuit breaker, LangGraph routing, and PostgreSQL preference memory, it enforces SafeCart policies, DB-persisted chat restrictions, ConfirmLock previews, and a server Yes Gate excluding place_order from the model.
Verified at 40/40 official live intents (0% violations), 30 Postgres tests, and Chromium E2E.
```
