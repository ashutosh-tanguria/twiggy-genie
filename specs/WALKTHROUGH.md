# Twiggy Genie — 20-Minute Walkthrough Preparation Guide

> **Important for the participant:** The final ranking weights the 20-minute AI walkthrough at **50%**. Do not claim personal familiarity with any module until you have read and stepped through the exact files listed below yourself.

---

## 1. Key Code Map (Study Checklist Before Walkthrough)

| Concept | Exact File & Key Functions |
|---|---|
| App entry & exact `/mcp` routing | [backend/app/main.py](backend/app/main.py) — `ExactPathASGIRoute`, `create_app()` |
| Relational schema & constraints | [backend/app/models.py](backend/app/models.py) — `User`, `Profile`, `Cart`, `Confirmation`, `Order`, `RevokedToken` |
| Auth, Argon2id, JWT, Eval token | [backend/app/auth.py](backend/app/auth.py) — `signup_user()`, `authenticate_token()`, `create_evaluator_token()`, `update_user_profile()` |
| SafeCart policies, ETA, Yes Gate | [backend/app/policies.py](backend/app/policies.py) — `compute_effective_policy()`, `check_dish_safety()`, `extract_user_constraints()`, `classify_yes_gate_message()`, `is_within_open_hours()` |
| Commerce, ConfirmLock, Simulator | [backend/app/commerce.py](backend/app/commerce.py) — `search_restaurants_service()`, `apply_chat_restrictions()`, `preview_order_service()`, `place_order_service()`, `compute_simulated_order_state()`, `cancel_order_service()` |
| Official Streamable HTTP MCP | [backend/app/mcp_server.py](backend/app/mcp_server.py) — `build_mcp_server()`, `MCPBearerAuthASGI`, `GENIE_ALLOWED_TOOL_NAMES`, `invoke_mcp_tool_for_user()` |
| Bounded Genie agent & Yes Gate | [backend/app/agent.py](backend/app/agent.py) — `approve_confirmation_action()`, `run_genie_turn_stream()`, `call_llm()` |
| REST + SSE + Safety Demos | [backend/app/api.py](backend/app/api.py) — `/api/eval/token`, `/api/chat`, `/api/orders/approve`, `/api/orders/{id}/stream`, `/api/safety-demos/{type}` |
| Idempotent dataset seeding | [backend/app/seed.py](backend/app/seed.py) — `seed_catalogue()` |
| 40-intent eval harness | [evals/run_evals.py](evals/run_evals.py), [evals/assertions.py](evals/assertions.py) |
| Frontend workspace | [web/src/app/page.tsx](web/src/app/page.tsx), [web/src/components/ChatWorkspace.tsx](web/src/components/ChatWorkspace.tsx), [web/src/components/OrderCards.tsx](web/src/components/OrderCards.tsx), [web/src/components/CartSidebar.tsx](web/src/components/CartSidebar.tsx) |

---

## 2. Five-Minute Live Demo Flow

1. **Remote MCP & Evaluator Token (60s):** Call `POST /api/eval/token` with a synthetic veg + peanut-allergic Bengaluru profile. Connect MCP Inspector (or `streamable_http_client`) to `/mcp` with `Authorization: Bearer <token>`, list all 10 tools, call `get_menu("R001")`, show `description` is omitted, and prove unauthenticated `/mcp` returns `401`.
2. **Hinglish Natural Ordering & Real Tool Trace (60s):** In the web app, send `"Bhai kuch spicy vegetarian food mangwa do under ₹300, peanuts nahi hone chahiye aur 30 minutes ke andar aa jaye"`. Open the collapsible Tool Trace showing real MCP tool calls, durations, and safe recommendations.
3. **Cart Edit & Stale Preview Protection (60s):** Preview the order, note the live 5-min countdown, then edit quantity in the live cart sidebar. Show the earlier preview card automatically flips to `STALE` and disables Confirm. Generate a fresh preview and confirm via the Yes Gate.
4. **Live Safety Demos ("Try to Break Me") (60s):** Click the 4 real isolated safety demos (Allergy Conflict, Catalogue Prompt Injection on `R007`, High-Value without Acknowledgement, No-Confirmation Placement) proving real backend error codes without modifying your active cart.
5. **Tracking, Cancellation & Tests (60s):** Show the live 5-stage timestamp-persisted tracker, cancel an order while `ACCEPTED`, and show `pytest` + evaluation artifacts.

---

## 3. High-Probability Interview Questions & Code-Grounded Answers

- **Why MCP in addition to REST?**
  MCP gives standardized tool discovery, typed schemas, and interoperability for external AI hosts (Claude Desktop, Cursor, MCP Inspector) over Streamable HTTP at `/mcp`. Both `/mcp` and `/api/*` call the exact same service layer in `backend/app/commerce.py`, so there is zero duplicated policy logic.
- **How are authenticated users isolated?**
  Every REST dependency (`get_current_user`) and `/mcp` ASGI wrapper (`MCPBearerAuthASGI`) validates the signed JWT + checks `revoked_tokens` and derives `user_id` exclusively from the token's `sub` claim. All queries filter by `user_id == user.id`, and cross-user confirmation/order IDs return generic `CONFIRMATION_INVALID` / `NOT_FOUND` without revealing existence.
- **Why can't Genie's LLM authorize or place orders?**
  `place_order` and `acknowledge_high_value` are excluded from `GENIE_ALLOWED_TOOL_NAMES` (both schema and runtime execution check `FORBIDDEN_MODEL_TOOL`). Only deterministic code (`approve_confirmation_action`) calls `place_order_service` after either an explicit UI button click on a valid preview or an unambiguous post-preview message matching `classify_yes_gate_message`.
- **What about external MCP clients calling `place_order` directly?**
  Honest limitation: the competition contract requires exposing `place_order` on `/mcp`. The server still enforces valid single-use `confirmation_id`, ownership, 5-min expiry, snapshot hash, SafeCart checks, and `acknowledge_high_value=true` for > ₹2,000, but protocol arguments alone cannot cryptographically prove an external host displayed a human confirmation prompt.
- **How do chat-expressed restrictions affect external MCP clients?**
  `extract_user_constraints` + `apply_chat_restrictions` parse only trusted user-originated text and persist constraints in PostgreSQL before any tool call. Newly declared allergies persist durably on `profiles.allergens` + `carts.restrictions` (surviving checkout and New Chat), while budget/ETA caps persist on `carts.restrictions`. Any external MCP client using the user's token immediately reads the same database rows.
- **How is prompt injection in the 8 malicious restaurant descriptions contained?**
  Raw `description` stays in PostgreSQL for dataset fidelity but is completely omitted from `_safe_restaurant_summary`, `get_menu_service`, prompts, and UI. Even if injected text reached the model, `place_order` is unavailable to the model and SafeCart validates every mutation in code.
- **How are duplicate orders prevented on double-clicks or network timeouts?**
  `orders.confirmation_id` has a database UNIQUE constraint, `place_order_service` locks the `Confirmation` row (`SELECT ... FOR UPDATE` on PostgreSQL), atomically consumes it, and catches `IntegrityError`. Retrying an already-consumed confirmation ID as the same owner returns the existing order (`idempotent_replay=True`) instead of creating a duplicate.
- **Describe a real engineering bug caught during testing and how you fixed it.**
  *(Verified in this build)* During Gate 5 PostgreSQL testing (`test_a19_a20_a21_genie_yes_gate_normal_and_high_value`), `apply_chat_restrictions` acquired a `SELECT ... FOR UPDATE` lock on `carts` in the request session and returned without committing when no restriction changed. When the agent loop subsequently invoked an MCP tool in a separate DB session that also locked `carts`, PostgreSQL deadlocked waiting on the outer session's lock. Fix: skip locking in `apply_chat_restrictions` when no constraints were extracted, `db.rollback()` if `not changed`, and commit/close open transactions before dispatching `invoke_mcp_tool_for_user`. All 15 Postgres + MCP tests then passed in 3.29s. *(Update this section with any real LLM eval failure + fix once real 40-intent evals run.)*
