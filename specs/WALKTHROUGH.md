# Twiggy Genie V3.0 — 20-Minute AI Walkthrough Preparation Guide

> **Important for the participant:** The AI walkthrough accounts for **50%** of the final competition score. Review the prioritized files below directly and verify live behavior yourself before the interview. Never claim personal verification of any step you have not personally run.

---

## 1. Prioritized Manual Review Checklist (Read in This Order)

1. **[backend/app/policies.py](backend/app/policies.py) & [backend/app/trust.py](backend/app/trust.py)** — SafeCart policy intersection/union, English/Hinglish/Hindi Devanagari constraint extraction, strict Yes Gate, and Genie Trust provenance/uncertainty fail-safe rules.
2. **[backend/app/food_passport.py](backend/app/food_passport.py)** — 4-layer Food Passport, versioned snapshots, conflict detection, PII/credential-free JSON export, and non-weakening JSON import.
3. **[backend/app/optimizer.py](backend/app/optimizer.py) & [backend/app/what_if.py](backend/app/what_if.py)** — Pareto-frontier multi-objective Genie Negotiator (Best Value, Fastest Delivery, Best Rated/Balanced + verified catalogue trade-offs) and Advanced What-If Intelligence.
4. **[backend/app/recovery.py](backend/app/recovery.py) & [backend/app/autopilot.py](backend/app/autopilot.py)** — Genie Rescue unified state machine (`DETECTED -> RECONCILED -> RECOVERABLE | BLOCKED -> USER_REVIEW -> COMPLETED`), PostgreSQL `Idempotency-Key`, and Genie Autopilot (saved recurring plans that never auto-order).
5. **[backend/app/commerce.py](backend/app/commerce.py) & [backend/app/groups.py](backend/app/groups.py)** — Shared commerce layer, ConfirmLock, Order Decision Receipts, and hardened Group Dining (`FOR UPDATE` locking, idempotent checkout, host-only participant removal, post-preview member safety revalidation).
6. **[backend/app/mcp_server.py](backend/app/mcp_server.py) & [backend/app/auth.py](backend/app/auth.py)** — Official FastMCP `/mcp`, 10 MCP tools vs 9 Genie tools (excluding `place_order`), scoped MCP tokens (`INSUFFICIENT_SCOPE`), and 5 sandboxed MCP Apps UI resources.
7. **[backend/app/agent.py](backend/app/agent.py), [agent_graph.py](backend/app/agent_graph.py) & [express.py](backend/app/express.py)** — Conservative 0-LLM Genie Express fast paths, deterministic Yes Gate, failed-modification preview invalidation, LangGraph capability routing, and grounding self-verifier.
8. **[backend/app/providers.py](backend/app/providers.py), [observability.py](backend/app/observability.py) & [migrations/versions/0004_v3_0_production.py](migrations/versions/0004_v3_0_production.py)** — Commercial provider isolation, OpenTelemetry metrics/probes (`/healthz`, `/readyz`, `/api/ops/metrics`), and additive V3.0 schema.
9. **[web/src/components/FoodPassportSection.tsx](web/src/components/FoodPassportSection.tsx), [OrderCards.tsx](web/src/components/OrderCards.tsx), [ProfilePanel.tsx](web/src/components/ProfilePanel.tsx), [page.tsx](web/src/app/page.tsx)** — Progressive-disclosure consumer UI, Pareto trade-offs, Genie Trust badges, Food Passport export/import, Autopilot, and Genie Rescue reconnect banner.
10. **[evals/run_evals.py](evals/run_evals.py), [scripts/load_test.py](scripts/load_test.py), [scripts/verify_mcp_apps.py](scripts/verify_mcp_apps.py), [scripts/backup_restore.sh](scripts/backup_restore.sh)** — All independent verification harnesses and measured V3.0 reports.

---

## 2. Genuine Defects Observed & Fixed (Strong Walkthrough Talking Points)

1. **Failed Cart Modification Leaving Prior Preview Active (V2.0):** Modifying a previewed cart into an over-budget state previously left `conv.pending_confirmation_id` active. Fixed deterministically so failed mutations immediately invalidate pending previews.
2. **Group Dining Checkout Race & Stale Member Allergies (V3.0):** Audit revealed `approve_group_order_service` lacked `FOR UPDATE` confirmation locking and live member allergy re-checks. Fixed with row locking, idempotent replay, and full revalidation at placement.
3. **PG17 Client → PG16 Server Restore Incompatibility (V3.0):** Real isolated backup/restore testing caught `SET transaction_timeout = 0;` emitted by `pg_dump` 17. Fixed cleanly and verified full 120-restaurant / 3,000-dish restoration.
4. **Load-Test Endpoint Audit Catch (V3.0):** Initial load test reported `orders_placed: 0` with `0` 5xx errors because it hit `/api/orders/place` (404) instead of `/api/orders/approve`. Inspecting JSON caught it immediately; fixed to flag all `>=400` responses and verified `85/85` atomic orders with `0` duplicates across `255` simultaneous confirmation races.

---

## 3. Recommended 10-Step Live Walkthrough Demo

1. **Profile & Genie Food Passport:** Show 4-layer Food Passport, export PII-free JSON, attempt an import that drops an allergy (show existing protection preserved), and save a recurring weekday Autopilot plan (highlighting manual confirmation only).
2. **Pareto-Frontier Genie Negotiator:** Ask `"Plan dinner for four under ₹1,000. Two are vegetarian and one has a dairy allergy."` Show Best Value / Fastest Delivery / Balanced Choice cards with verified catalogue trade-offs and Genie Trust provenance badges.
3. **Advanced What-If Intelligence:** Trigger tight ETA/budget constraints; show plain-English explanation + collapsible technical details + explicit user-authorized action buttons.
4. **Hinglish / Hindi & Failed-Modification Safety:** Test multilingual safety & confirm that failed cart edits invalidate prior previews.
5. **Genie Shield 8/8:** Run all 8 real isolated safety attacks without touching the user's cart.
6. **ConfirmLock, >₹2,000 2-Step & Order Decision Receipt:** Place a standard and high-value order; expand Order Decision Receipt showing all server-verified checks & provenance.
7. **Hardened Group Dining:** Show expiring/revocable invite, privacy-safe shared safety rules, host-only member removal/budget update, and idempotent host checkout.
8. **Genie Secure Connect & MCP Apps:** Mint a scoped read-only MCP token, verify `INSUFFICIENT_SCOPE` on `place_order`, revoke by `jti`, and show `scripts/verify_mcp_apps.py`.
9. **Production Hardening Evidence:** Show `/readyz`, `scripts/load_test.py` (50 VUs, 0 duplicates), `scripts/backup_restore.sh`, and `.github/workflows/ci.yml`.
10. **Evaluation Progression:** Compare V1.1 (11.37s) → V2.0 (7.96s) → V3.0 (**5.03s mean, 12.15s P95, 40/40, 0% violations**).

---

## 4. Competition Submission Description (Strictly ≤ 600 Characters)

> **Character count:** 582 characters (verified strictly ≤ 600, factual, grounded in measured V3.0 results).

```text
Twiggy Genie V3.0 is a production-hardened AI food concierge & remote Streamable HTTP MCP server (/mcp, 10 tools, scoped tokens, 5 MCP Apps UI resources) over an unmodified 120-restaurant, 3,000-dish PostgreSQL catalogue.
Includes Genie Food Passport, Pareto-frontier Genie Negotiator, What-If counterfactuals, Genie Rescue reconciliation, Genie Trust provenance, Autopilot saved plans, SafeCart, ConfirmLock, Order Decision Receipts & hardened Group Dining.
Verified: 40/40 live evals (5.03s mean, 0% violations), 100/100 stress, 48 Postgres tests & 50-VU load test (0 duplicates).
```
