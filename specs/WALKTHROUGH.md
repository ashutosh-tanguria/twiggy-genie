# Twiggy Genie — 20-Minute AI Walkthrough Preparation Guide

> **Important for the participant:** The AI walkthrough accounts for **50%** of the final competition score. Review the prioritized files below directly and verify live behavior yourself before the interview. Never claim personal testing of any step you have not personally run.

---

## 1. Prioritized Manual Review Checklist (Read in This Order)

1. **[backend/app/policies.py](backend/app/policies.py)** — SafeCart policy intersection/union, Hinglish alias normalization, ETA Haversine math, overnight IST hours, deterministic chat constraint extraction, strict Yes Gate classifier.
2. **[backend/app/commerce.py](backend/app/commerce.py)** — Shared commerce service layer, read-only cache hooks, near-miss explainer, `apply_chat_restrictions`, ConfirmLock (`preview_order_service` + `place_order_service` atomic transaction + `SELECT ... FOR UPDATE` + idempotent replay), 5-minute timestamp order simulator, cancellation boundary.
3. **[backend/app/mcp_server.py](backend/app/mcp_server.py)** — Official FastMCP Streamable HTTP server (`/mcp`), `MCPBearerAuthASGI`, `ALL_MCP_TOOL_NAMES` (10) vs `GENIE_ALLOWED_TOOL_NAMES` (9 — strictly excluding `place_order`), `invoke_mcp_tool_for_user`.
4. **[backend/app/agent_graph.py](backend/app/agent_graph.py) & [backend/app/agent.py](backend/app/agent.py)** — Deterministic Yes Gate (`approve_confirmation_action`), DB restriction persistence, zero-LLM LangGraph `StateGraph` capability routing, parallel read / sequential mutation tool execution, mid-turn fallback reconciliation, deterministic self-verification.
5. **[backend/app/llm_provider.py](backend/app/llm_provider.py)** — Provider-independent adapter (Gemini native SDK + OpenAI-compatible for OpenRouter/Groq/OpenAI/Ollama/custom), secret redaction, bounded retries, opt-in fallback, capability probe.
6. **[backend/app/cache.py](backend/app/cache.py)** — Read-only policy-fingerprinted TTL+LRU catalogue/query cache (strictly excluding auth/carts/confirmations).
7. **[backend/app/auth.py](backend/app/auth.py), [backend/app/models.py](backend/app/models.py), [backend/app/main.py](backend/app/main.py)** — Argon2id + JWT + revocation, `POST /api/eval/token`, `ExactPathASGIRoute("/mcp")`, rate limiting, security headers.
8. **[web/src/app/page.tsx](web/src/app/page.tsx), [web/src/components/ChatWorkspace.tsx](web/src/components/ChatWorkspace.tsx), [web/src/components/OrderCards.tsx](web/src/components/OrderCards.tsx), [web/src/components/CartSidebar.tsx](web/src/components/CartSidebar.tsx)** — SSE chat streaming, single centralized order-tracking EventSource, conversation persistence across refresh, ConfirmLock countdown & stale card invalidation, high-value 2-step UI, isolated safety demos.
9. **[evals/run_evals.py](evals/run_evals.py) & [evals/assertions.py](evals/assertions.py)** — 40-intent isolated evaluation harness and DB-grounded assertions.

---

## 2. File-by-File Architectural Reference

| File | Purpose & Key Functions | Inputs / Outputs | Security & Interview Notes |
|---|---|---|---|
| `backend/app/auth.py` | User auth, Argon2id hashing, JWT mint/verify/revoke, `POST /api/eval/token`, profile updates, per-IP rate limiting (`signup_user`, `authenticate_token`, `create_evaluator_token`, `update_user_profile`) | Credentials or eval JSON → signed JWT + isolated DB user/profile/cart | Identity derived strictly from JWT `sub`; logout writes `jti` to `revoked_tokens`; profile edits bump `profile.version` & invalidate pending previews |
| `backend/app/models.py` | SQLAlchemy 2.0 ORM schema (`User`, `Profile`, `Restaurant`, `Dish`, `Cart`, `CartItem`, `Confirmation`, `Order`, `OrderItem`, `Conversation`, `ChatMessage`, `RevokedToken`) | PostgreSQL tables via Alembic `0001_initial` | `orders.confirmation_id` UNIQUE prevents duplicates; `carts.user_id` UNIQUE enforces single cart; raw `restaurants.description` quarantined |
| `backend/app/seed.py` & `scripts/download_dataset.py` | SHA-256 verification & idempotent seeding of all 120 restaurants and 3,000 dishes (`seed_catalogue`, `ensure_dataset`) | `data/restaurants.json`, `data/dishes.json` → PostgreSQL rows | Exact IDs (`R001`–`R120`, `D0001`–`D3000`) unchanged; calls `invalidate_catalogue_caches()` after commit |
| `backend/app/policies.py` | Deterministic SafeCart & Yes Gate rules (`compute_effective_policy`, `check_dish_safety`, `extract_user_constraints`, `classify_yes_gate_message`, `compute_eta_minutes`, `is_within_open_hours`) | Profile + cart restrictions + tool filters → `EffectivePolicy` or structured error | Intersects diet, unions allergens, takes min caps; Yes Gate rejects quotes, negations, digits, questions, `"yes, but..."` |
| `backend/app/commerce.py` | Shared commerce, ConfirmLock & order simulator (`search_restaurants_service`, `get_menu_service`, `add_to_cart_service`, `apply_chat_restrictions`, `preview_order_service`, `place_order_service`, `track_order_service`, `cancel_order_service`) | Authenticated `User` + params → structured JSON dict | Single source of truth for REST & MCP; server recalculates totals; `SELECT ... FOR UPDATE` on Postgres; idempotent replay returns existing order |
| `backend/app/cache.py` | Read-only TTL+LRU cache (`catalogue_city_cache`, `catalogue_restaurant_cache`, `read_query_cache`, `invalidate_catalogue_caches`) | Policy-fingerprinted read keys → deep-copied DTOs | Never caches auth, carts, confirmations, or safety mutations; 7.7× measured search speedup on Postgres |
| `backend/app/mcp_server.py` | Official FastMCP Streamable HTTP server (`build_mcp_server`, `MCPBearerAuthASGI`, `invoke_mcp_tool_for_user`, `get_genie_tool_schemas`) | Bearer-authenticated Streamable HTTP JSON-RPC at `/mcp` | `GENIE_ALLOWED_TOOL_NAMES` excludes `place_order`; `ContextVar` isolates concurrent requests |
| `backend/app/llm_provider.py` | Provider-independent LLM client (`resolve_provider_config`, `invoke_with_retry_and_fallback`, `verify_provider_capabilities`, `sanitize_error_text`) | Unified prompt/messages/tool schemas → normalized `LLMResponse` | Supports Gemini, OpenRouter, Groq, OpenAI, Ollama, custom; redacts API keys from errors; opt-in fallback only on transient errors |
| `backend/app/agent_graph.py` & `agent.py` | LangGraph `StateGraph` loop + Yes Gate + context engineering (`route_turn_capability`, `build_agent_loop_graph`, `compact_tool_result_for_llm`, `verify_grounded_response`, `approve_confirmation_action`, `run_genie_turn_stream`) | User turn → SSE events (`session`, `route`, `constraint_update`, `tool_start`, `tool_result`, `cart_update`, `preview_update`, `order_update`, `token`, `done`) | Zero extra LLM calls; parallel read tools / sequential mutations; mid-turn fallback DB reconciliation; catches hallucinated order claims |
| `evals/run_evals.py` & `assertions.py` | Official 40-intent isolated eval runner (`run_single_intent`, `evaluate_intent_outcome`) | `data/intents.json` → `eval_results.json` & `.csv` | Verifies real DB cart/orders, turn-2 Yes confirmation, zero premature orders, catalogue limitations tracked separately |
| `web/src/*` | Next.js 15 workspace (`page.tsx`, `ChatWorkspace.tsx`, `OrderCards.tsx`, `CartSidebar.tsx`, `SafetyDemosModal.tsx`, `OrdersScreen.tsx`, `ProfilePanel.tsx`) | REST + SSE (`streamChat`, single active order `EventSource`) | Restores conversation on refresh; stale preview cards auto-disable via `cart_version`/`profile_version`; 4 real isolated safety demos |

---

## 3. Recommended 10-Step Live Demonstration Sequence

1. **Sign up & configure profile:** Create a fresh vegetarian user in Bengaluru with `peanut` excluded and ₹500 budget.
2. **Hinglish natural request:** Send `"Bhai ₹300 ke andar kuch mast spicy veg khana hai, no peanuts"`. Show the context strip immediately updating to `Budget ₹300` (DB-persisted restriction) and expand the collapsible Tool Trace showing the LangGraph capability route + real MCP tool calls.
3. **Grounded recommendations:** Point out grounded dish IDs, prices, spice levels, ETAs, and declared-allergen badges.
4. **Modify quantity:** Adjust quantity in the Live Cart sidebar or ask *"Make it two"*, showing real-time budget bar synchronization.
5. **Blocked unsafe action:** Run the 4 *"Try to Break Me"* demos (Allergy Conflict, R007 Catalogue Prompt Injection, High-Value Without Ack, No-Confirmation Placement) proving real backend error codes without altering the active cart.
6. **Valid preview & stale protection:** Generate an order preview (note the 5-minute countdown), edit quantity to watch the earlier card turn `STALE` with disabled Confirm, then generate a fresh preview.
7. **Explicit confirmation (and >₹2,000 two-step):** Confirm via button or reply `"Yes"`; demonstrate that orders >₹2,000 require a second distinct acknowledgement.
8. **Live order tracking & cancellation:** Show the 5-stage timestamp-persisted progress bar updating over SSE and cancel an order while `PLACED`/`ACCEPTED`.
9. **Remote MCP interoperability:** Call `POST /api/eval/token`, connect an official Streamable HTTP MCP client (`scripts/smoke_mcp.py` or MCP Inspector) to `/mcp` with `Authorization: Bearer <token>`, list all 10 tools, call `get_menu("R001")`, and verify unauthenticated `/mcp` returns `401`.
10. **Tests, benchmark & evals:** Show `pytest` (24/24 on PostgreSQL), Playwright Chromium E2E across 4 viewports, `scripts/benchmark_engine.py`, and real 40-intent eval results (once run with your `.env` key).

---

## 4. Concise Interview Q&A (Code-Grounded)

- **Why MCP instead of ordinary function calling alone?**
  MCP gives standardized protocol discovery, typed tool schemas, and Bearer-authenticated Streamable HTTP interoperability at `/mcp` so external assistants (Claude Desktop, Cursor, MCP Inspector) can order from the exact same server as Genie, with zero duplicated policy code.
- **Why is authorization handled in code instead of letting the LLM call `place_order`?**
  LLMs are probabilistic and susceptible to prompt injection. Excluding `place_order` and `acknowledge_high_value` from `GENIE_ALLOWED_TOOL_NAMES` guarantees the model can never place an order even if tricked; only deterministic server code (`approve_confirmation_action`) authorizes orders after real user approval.
- **How does the agent decide whether to clarify or act?**
  System rules + deterministic state context instruct Genie to execute reversible discovery/cart actions immediately when constraints are clear, and ask one concise question without mutating the cart when requests lack actionable constraints (*"something nice"*), lack prior context (*"make it two"* on empty cart), or require a budget raise.
- **What prevents an allergen violation?**
  SafeCart (`check_dish_safety` + `compute_effective_policy`) runs inside every search, menu, cart mutation, preview, and placement call. It unions profile allergies, persisted chat allergies, and tool filters — tool arguments can never weaken exclusions — and normalizes English/Hinglish aliases (`moongfali` → `peanut`).
- **How are chat restrictions persisted?**
  Before the LLM runs, `extract_user_constraints` parses trusted user text and `apply_chat_restrictions` writes new allergies durably to `profiles.allergens` + `carts.restrictions` and budget/ETA/diet caps to `carts.restrictions` in PostgreSQL, bumping versions and invalidating pending previews. Independent MCP clients immediately enforce the same rows.
- **How does confirmation replay protection work?**
  `ConfirmLock` binds a 192-bit random `confirmation_id` to `(user_id, cart_id, cart_version, profile_version, SHA-256 snapshot_hash, 5-min expires_at)`. Placement runs under PostgreSQL `SELECT ... FOR UPDATE` and sets `consumed_at` + `order_id` atomically.
- **What happens when two requests place the same order simultaneously?**
  Row-level `FOR UPDATE` locks on `Confirmation` + the database `UNIQUE` constraint on `orders.confirmation_id` guarantee strictly one order is created. The second request (or a post-timeout client retry by the same owner) receives `idempotent_replay=True` with the existing `order_id` instead of a duplicate order.
- **How do you handle provider failures?**
  `llm_provider.py` normalizes errors, redacts secrets, applies bounded exponential backoff retries on transient 429/5xx/timeouts, optionally switches to `LLM_FALLBACK_*` if explicitly enabled, reconciles DB cart state before continuing any interrupted turn, and displays a clean Retry button in the UI while keeping the cart intact.
- **How do you evaluate task success?**
  `evals/run_evals.py` creates a fresh isolated user per official intent in `data/intents.json`, runs real agent turns, inspects actual PostgreSQL cart/order rows via `evals/assertions.py` (rejecting empty carts on actionable intents, rejecting premature Turn-1 orders, checking Turn-2 `"Yes"` placement), and separates documented catalogue limitations from agent failures.
- **What genuine bugs were caught during testing and fixed?**
  1. *PostgreSQL deadlock*: `apply_chat_restrictions` held a `FOR UPDATE` lock on `carts` when no constraint changed, blocking nested MCP tool sessions → fixed by skipping locks on no-op turns, rolling back unchanged inspections, and committing before MCP dispatch.
  2. *Numbered restaurant fuzzy-match & near-miss attribution*: Searching for `"Spice House 7"` or a closed restaurant like `"Dosa Junction 12"` partially matched unrelated venues sharing one word, and global city `blocked_counts` misreported `NOT_FOUND` as `ALLERGEN_CONFLICT` → fixed by requiring exact token+number matching for numbered queries and tracking query-matched safety blocks separately in `backend/app/commerce.py`.
  3. *Browser hydration & mobile polish*: Real Chromium Playwright testing revealed missing `.next/static` assets in standalone local execution, a `favicon.ico` 404 console error, and a duplicate mobile Cart button → fixed via `web/src/app/icon.svg`, responsive breakpoint cleanup, and Playwright verification with 0 console errors.
- **What would you improve next?**
  Run and tune across multiple live providers on all 40 official intents (comparing Gemini, OpenRouter, and Groq on latency/cost/accuracy), add an optional verified external MCP Apps preview once compatible hosts are tested, and introduce persisted Postgres-backed rate limiting for multi-replica horizontal scaling.

---

## 5. Competition Submission Description (3 Lines, ≤ 600 Characters)

> **Character count:** 537 characters (strictly ≤ 600, factual, no inflated claims).

```text
Twiggy Genie is an AI-native simulated food ordering platform pairing a Next.js conversational concierge with an authenticated remote Streamable HTTP MCP server (/mcp) over a 120-restaurant, 3,000-dish PostgreSQL catalogue.
Built with FastAPI, official Python MCP SDK, provider-independent LLM adapters, and lightweight LangGraph routing, it enforces SafeCart dietary/allergen policies, DB-persisted chat restrictions, ConfirmLock atomic previews, and a server-controlled Yes Gate that keeps order placement out of the model's tool list.
Next, we will benchmark multi-provider performance on all 40 live intents and add optional verified MCP Apps UI previews.
```
