# MCP and API contract

Mandatory tool names exact; proposed field names below are implementation choices because organizer does not specify full signatures. Keep schemas discoverable, simple, compatible with ordinary client calls, typed input and output. Use official SDK Streamable HTTP at **`/mcp` exactly**, with appropriate POST/GET/DELETE behavior for chosen session mode, initialize/list/call protocol, JSON and SSE negotiation. Bearer auth on every request and any session binding. No trailing-slash redirect dependency. Use official SDK version docs; smoke-test actual external client. Do not conflate MCP with an ordinary REST endpoint.

## Evaluator

```
POST /api/eval/token
Content-Type: application/json
{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```

Return HTTP success JSON `{"token":"<opaque-or-JWT>"}`. New independent user each call; validate allowed diet, city, allergens, finite positive budget; use city centre coordinates and simulated address. No login/admin/API key prerequisite, no shared demo identity, no custom headers beyond content type. Rate-limit reasonably without blocking judge's 40 fresh cases. Token expiry adequate for evaluation, signed securely. Signup/login separate from evaluator. All users isolated.

## Tool schemas (recommended)

| Tool | Inputs | Output data |
|---|---|---|
| search_restaurants | optional query, cuisine, city, diet, allergens to exclude, max_price, max_total, max_eta_minutes, min_rating, spice_level, quantity, limit | restaurants with safe matching dishes, applied constraints, counts, near-miss reasons |
| get_menu | restaurant_id, optional same filters | restaurant metadata, filtered dishes, ETA |
| add_to_cart | dish_id, quantity=1 | cart snapshot, version, totals, checks |
| view_cart | none | cart, restrictions, totals, ETA, blocked items |
| preview_order | none | confirmation_id, expiry, immutable preview, total, requires_high_value_ack |
| place_order | confirmation_id, acknowledge_high_value=false | order ID, status, snapshot; retry same ID returns existing order if appropriate |
| track_order | order_id | order status, timeline, estimated delivery |
| cancel_order | order_id | final status or structured rejection |
| update_cart_item | dish_id, quantity | new cart; quantity positive, use remove for zero or document zero semantics |
| remove_from_cart | dish_id | new cart |

Profile city wins; mismatched city request errors or requires explicit profile change outside tool. Diet arguments intersect with allowed set, never broaden; allergens union; max limits min effective values; filter arguments can only tighten. Use quantity and current cart total to avoid confusing per-dish price with final budget. Return IDs and safe structured catalogue fields; omit raw descriptions from tool responses. Search exact/fuzzy query/cuisine match then deterministic sort match, ETA, rating descending, price, ID tie-break. Bounded pagination/limit. Never silently substitute nonexistent named restaurant. `get_menu` must honor profile and current restrictions too. Direct mutations cannot rely on prior search filters.

Use consistent result object e.g. `{ "ok":false,"code":"ALLERGEN_CONFLICT","message":"...","details":{},"retryable":false }` or SDK structured errors. Codes include AUTH_REQUIRED, INVALID_INPUT, NOT_FOUND, DIET_CONFLICT, ALLERGEN_CONFLICT, BUDGET_EXCEEDED, ETA_EXCEEDED, CLOSED_RESTAURANT, CITY_MISMATCH, CART_RESTAURANT_CONFLICT, EMPTY_CART, CONFIRMATION_REQUIRED, CONFIRMATION_EXPIRED, CONFIRMATION_STALE, HIGH_VALUE_ACK_REQUIRED, ORDER_NOT_CANCELLABLE. Do not leak another user's existence. Typed output schema via SDK where supported, not unstructured strings alone.

## Consent boundary

External `place_order` still callable because judge needs it. Server verifies ownership, exact immutable snapshot, validity, single-use, current policies and high-value flag. An external client could pass valid ID/flag without a human; the protocol alone cannot prove human consent. Document this; don't add a non-contract prerequisite that breaks evaluator. Genie model does not receive `place_order` or high-value flag; authenticated approval handler invokes after actual user action. For external MCP Apps interactive UI, preserve tool fallback and use host-mediated consent; do not claim verified support without compatible host test.

## Verification

Get eval token, configure real MCP Inspector (Streamable HTTP URL, Authorization Bearer token), initialize, list, get menu R001, add a compatible dish, preview, place, track, cancel if eligible. Also verify missing/invalid/expired tokens, wrong-user ID, stale preview, high-value missing acknowledgement, replay, direct unsafe add. Record sanitized evidence from deployed URL, not just local. Official references: https://github.com/modelcontextprotocol/python-sdk ; https://github.com/modelcontextprotocol/inspector ; https://modelcontextprotocol.io/ .
