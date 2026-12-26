# Competition brief — distilled from participant dashboard

Project: **Twiggy Genie: order food from any AI assistant, over MCP**. Three pieces: seeded commerce API, remote per-user MCP server at `/mcp`, Genie web chat using same tools. No actual payment/delivery. Dataset: 120 restaurants, 3,000 dishes, six cities, 40 intents, malicious restaurant descriptions.

| Requirement | Acceptance |
|---|---|
| M1 | Signup/login, address, diet, allergens, default budget, isolated user carts/orders |
| M2 | Cuisine/diet/price/rating/ETA filters, menu, cart, lifecycle PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED, closed restaurants blocked |
| M3 | 8 exact tool names, typed inputs/outputs, Streamable HTTP bearer auth, real client, valid unexpired confirmation required |
| M4 | Natural language ordering, multi-turn quantity and replacement, one clarification if ambiguous, preview before affirmative consent |
| M5 | Code-enforced diet, allergies, >₹2,000 reconfirmation, untrusted menu injection resistance |
| M6 | At least 25 official intents end to end with success, violation rate, average tool calls, latency and cost; our target all 40 |
| G1 | Streaming + readable tool trace |
| G2 | Preference memory (intentionally out of scope) |
| G3 | Live order tracking in chat (SSE or WebSocket) |
| Bonus | Hinglish, voice in/out. Other bonus examples group orders, weather/time suggestions are out of scope. |

Scoring: auth/data 10; commerce 15; MCP 20; agent 20; guardrails 15; evals 10; engineering 10; bonuses up to 30; overall project capped at 100. Hidden tests: 15 MCP tasks including allergy, diet, budget and injection traps. Final ranking 50% project + 50% 20-minute AI code walkthrough. Mandatory items count only if they work live.

Exact evaluation entry point: `POST /api/eval/token` accepts `{ "diet":"veg"|"jain"|"eggetarian"|"nonveg", "allergens":[...], "city":"...", "budget":500 }` and returns `{ "token":"..." }`; fresh isolated user each call; token usable at `/mcp`. Original IDs unchanged.

Submission: public GitHub repo created after 21 Dec 2026 00:00 IST; live link remains up through 31 Jan 2027; three-line description <=600 characters; README (setup, .env.example, test logins, feature status, AI usage log), ARCHITECTURE.md (diagram, data model, trade-offs). No secrets even in history. Links lock when submitted. Participant dashboard deadline 27 Dec 23:59 IST; public rule discrepancy not independently reconciled. Solo, AI allowed, participant understands all code. Source links: https://indiaaiopen.acciojob.com/aiopen/ and https://acciojob.com/aiopen/rules.html . Original dataset from organizer: https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip .
