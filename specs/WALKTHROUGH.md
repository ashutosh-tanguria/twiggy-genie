# Twiggy Genie V2.0 — 20-Minute AI Walkthrough Preparation Guide

> **Important for the participant:** The AI walkthrough accounts for **50%** of the final competition score. Review the prioritized files below directly and verify live behavior yourself before the interview. Never claim personal testing of any step you have not personally run.

---

## 1. Prioritized Manual Review Checklist (Read in This Order)

1. **[backend/app/policies.py](backend/app/policies.py)** — SafeCart policy intersection/union, compound English/Hinglish allergen extraction, ETA Haversine math, overnight IST hours, strict Yes Gate classifier.
2. **[backend/app/commerce.py](backend/app/commerce.py)** — Shared commerce service layer, fuzzy Hinglish retrieval with strict numbered-venue protection, atomic `apply_meal_plan_to_cart_service`, `list_nearby_restaurants_service`, ConfirmLock (`preview_order_service` + `place_order_service` + persisted `decision_receipt_json`), 5-minute timestamp simulator.
3. **[backend/app/optimizer.py](backend/app/optimizer.py) & [backend/app/what_if.py](backend/app/what_if.py)** — Deterministic multi-diner meal optimizer, 7 Smart Combo modes, IST time-aware context, and minimal counterfactual What-If solver (never relaxes diet/allergens/city/open status).
4. **[backend/app/express.py](backend/app/express.py), [backend/app/agent_graph.py](backend/app/agent_graph.py) & [backend/app/agent.py](backend/app/agent.py)** — Conservative 0-LLM Genie Express fast paths, deterministic Yes Gate, failed-modification preview invalidation, LangGraph capability routing, parallel reads / sequential mutations, grounding self-verifier.
5. **[backend/app/mcp_server.py](backend/app/mcp_server.py)** — Official FastMCP Streamable HTTP server (`/mcp`), `MCPBearerAuthASGI`, 10 MCP tools vs 9 Genie tools (excluding `place_order`), and 5 sandboxed MCP Apps UI resources (`ui://twiggy-genie/*`).
6. **[backend/app/recovery.py](backend/app/recovery.py) & [backend/app/llm_provider.py](backend/app/llm_provider.py)** — PostgreSQL `Idempotency-Key` protection, 6-provider LLM adapter, `ProviderCircuitBreaker`, `Retry-After`, malformed arg coercion, secret redaction.
7. **[backend/app/preferences.py](backend/app/preferences.py) & [backend/app/groups.py](backend/app/groups.py)** — PostgreSQL soft preference memory (cancelled excluded, delivered vs placed accounting, pause/clear) and Group Dining (privacy-safe shared restrictions, expiring revocable invites, host-only ConfirmLock checkout).
8. **[backend/app/models.py](backend/app/models.py) & [migrations/versions/0003_v2_0_intelligence_and_groups.py](migrations/versions/0003_v2_0_intelligence_and_groups.py)** — Full relational schema across migrations `0001`–`0003`.
9. **[web/src/app/page.tsx](web/src/app/page.tsx), [ChatWorkspace.tsx](web/src/components/ChatWorkspace.tsx), [OrderCards.tsx](web/src/components/OrderCards.tsx), [ProfilePanel.tsx](web/src/components/ProfilePanel.tsx), [SafetyDemosModal.tsx](web/src/components/SafetyDemosModal.tsx), [GroupDiningModal.tsx](web/src/components/GroupDiningModal.tsx)** — Progressive-disclosure UI, MealPlanCard, WhatIfCard, collapsible Order Decision Receipt, Genie Shield 8/8, Genie Connect, Group Dining, Compass, Voice Concierge, and safe shell-only PWA (`web/public/sw.js`).
10. **[evals/run_evals.py](evals/run_evals.py), [evals/stress_suite.py](evals/stress_suite.py), [evals/results/eval_results.json](evals/results/eval_results.json)** — Official 40-intent evaluation (`40/40`, 7.96s mean), 100-scenario deterministic stress (`100/100`), and 12-scenario independent real-LLM stress (`12/12`).

---

## 2. Recommended 10-Step Live Walkthrough Demo

1. **Auth & Genie Compass:** Sign up, select a neighborhood preset (e.g., Indiranagar) or browser GPS in Profile, save, and inspect **Nearby Restaurants** (note simulated ETA disclaimer & zero coordinate leakage).
2. **Smart Combo Builder & Multi-Diner Genie Optimizer:** Tap **Complete Meal** or ask `"Plan dinner for four under ₹1,000. Two are vegetarian and one has a dairy allergy."` Show deterministic 55ms planning, edit a quantity on `MealPlanCard`, and click **Apply Plan to Cart** (atomic batch validation).
3. **Genie What-If Engine:** Ask for a tight 8-minute ETA or ultra-low budget; show compact What-If counterfactual cards with explicit user-authorized buttons (never relaxing allergies or diet).
4. **Hinglish, Grounded Comparison & Failed-Modification Safety:** Compare options in Hinglish, preview an order, attempt an over-budget quantity edit (`"Make it three"`), and show the prior preview invalidated so `"Yes"` cannot silently place the older preview.
5. **Genie Shield 8/8:** Open **Genie Shield**, expand the 4 Advanced Security Demos, and click **Run All 8** — live isolated attacks all blocked without touching the user's cart.
6. **ConfirmLock, High-Value 2-Step & Order Decision Receipt:** Place a standard order and a >₹2,000 2-step order; expand **Order Decision Receipt** inside Orders to inspect all 7 server-verified checks.
7. **Genie Memory Controls:** Show `"Your Usual"`, pause personalization, clear personalization, and verify order receipts & permanent allergies remain intact.
8. **Group Dining (Bonus):** Open **Group Dining**, create a session, show expiring/revocable invite code, privacy-safe shared safety enforcement, and host-only ConfirmLock checkout.
9. **Genie Connect & MCP Apps:** Open **Genie Connect (MCP)**, mint a masked personal bearer token, run **Test Connection** (10 tools + 5 MCP Apps UI resources), revoke the token, and show `scripts/smoke_mcp.py`.
10. **Independent Verification Evidence:** Show `pytest` (39/39), `evals/results/eval_results.json` (40/40, -30% mean / -43% P95 latency vs V1.1), `stress_deterministic_100.json` (100/100), `stress_independent_llm.json` (12/12), and Chromium Playwright E2E (0 console errors).

---

## 3. Competition Submission Description (Strictly ≤ 600 Characters)

> **Character count:** 563 characters (verified strictly ≤ 600, factual, grounded in measured V2.0 results).

```text
Twiggy Genie V2.0 is an AI-native Indian food concierge & authenticated remote Streamable HTTP MCP server (/mcp, 10 tools + 5 MCP Apps UI resources) over a 120-restaurant, 3,000-dish PostgreSQL catalogue.
Built with FastAPI, official MCP SDK, LangGraph, 6-provider LLM fallback, Genie Optimizer (multi-diner meal planning), What-If counterfactuals, 0-LLM Express paths, SafeCart, ConfirmLock, Order Decision Receipts, and Group Dining.
Verified at 40/40 official live intents (0% violations, 7.96s mean), 100/100 stress tests, 39 Postgres tests, and Chromium E2E.
```
