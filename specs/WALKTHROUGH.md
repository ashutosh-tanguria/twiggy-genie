# Twiggy Genie V3.0.1 — 20-Minute AI Walkthrough Preparation Guide

> **Important for the participant:** The AI walkthrough accounts for **50%** of the final competition score. Review the prioritized files below directly and verify live behavior yourself before the interview. Never claim personal verification of any step you have not personally run.

---

## 1. Prioritized Manual Review Checklist (Read in This Order)

1. **[backend/app/policies.py](backend/app/policies.py) & [backend/app/trust.py](backend/app/trust.py)** — SafeCart policy intersection/union (`compute_effective_policy`, `check_dish_safety`), English/Hinglish/Hindi Devanagari constraint extraction, strict Yes Gate (`classify_yes_gate_message`), and Genie Trust provenance/uncertainty fail-safe rules.
2. **[backend/app/commerce.py](backend/app/commerce.py) & [backend/app/groups.py](backend/app/groups.py)** — Shared commerce layer (`search_restaurants_service`, `add_to_cart_service`, `preview_order_service`, `place_order_service`), ConfirmLock, Order Decision Receipts, and hardened Group Dining (`FOR UPDATE` locking, two-step `confirm_high_value_step`, idempotent checkout, host-only participant removal, post-preview member safety revalidation).
3. **[backend/app/auth.py](backend/app/auth.py) & [backend/app/mcp_server.py](backend/app/mcp_server.py)** — Official FastMCP `/mcp`, 10 MCP tools vs 9 Genie tools (excluding `place_order`), scoped MCP tokens (`INSUFFICIENT_SCOPE`), REST isolation (`MCP_TOKEN_REST_FORBIDDEN`), operational auth (`require_ops_access`), and 5 sandboxed MCP Apps UI resources.
4. **[backend/app/agent.py](backend/app/agent.py), [agent_graph.py](backend/app/agent_graph.py) & [express.py](backend/app/express.py)** — Deterministic Yes Gate (`approve_confirmation_action` with `FOR UPDATE` + `confirm_high_value_step`), failed-modification preview invalidation, conservative 0-LLM Genie Express fast paths, LangGraph capability routing, parallel read / sequential mutation execution, and grounding self-verifier.
5. **[backend/app/optimizer.py](backend/app/optimizer.py) & [backend/app/what_if.py](backend/app/what_if.py)** — Pareto-frontier multi-objective Genie Negotiator (`_extract_pareto_frontier`, `_select_distinct_negotiator_plans`, `_attach_verified_tradeoffs`) and Advanced What-If counterfactuals.
6. **[backend/app/food_passport.py](backend/app/food_passport.py), [recovery.py](backend/app/recovery.py) & [autopilot.py](backend/app/autopilot.py)** — 4-layer Food Passport (16 KB cap, recursive secret check, non-weakening import), Genie Rescue state machine & `Idempotency-Key`, and Genie Autopilot (never auto-orders).
7. **[backend/app/db.py](backend/app/db.py), [api.py](backend/app/api.py) & [observability.py](backend/app/observability.py)** — Connection pool tuning (`20/30`), short-lived SSE polling sessions, OpenTelemetry telemetry wiring, `/healthz`, `/readyz`, `/api/ops/metrics`.
8. **[web/src/components/AuthScreen.tsx](web/src/components/AuthScreen.tsx), [ChatWorkspace.tsx](web/src/components/ChatWorkspace.tsx), [OrderCards.tsx](web/src/components/OrderCards.tsx), [GroupDiningModal.tsx](web/src/components/GroupDiningModal.tsx), [RichText.tsx](web/src/components/RichText.tsx)** — Judge-friendly "Try Genie" isolated demo, XSS-safe rendering, Pareto/What-If cards, ConfirmLock two-step UI, and shell-only PWA (`web/public/sw.js`).
9. **[backend/tests/test_v3_0_1_gold_release_hardening.py](backend/tests/test_v3_0_1_gold_release_hardening.py), [evals/run_evals.py](evals/run_evals.py), [scripts/load_test.py](scripts/load_test.py), [scripts/backup_restore.sh](scripts/backup_restore.sh)** — Independent verification harnesses and real measured reports.

---

## 2. Genuine Defects Caught & Fixed (High-Signal Walkthrough Talking Points)

1. **GitHub Actions CI Lockfile Failure (V3.0.1):** `requirements.lock` line 81 contained `-e file:///home/...` from `uv pip freeze`, breaking GitHub runners and `Dockerfile.backend`; `opentelemetry-api` was also undeclared in `pyproject.toml`. Fixed via `uv pip compile`, CI portability guard, and verified in a fresh Python 3.12 virtualenv.
2. **Operational & MCP Privilege Escalation (V3.0.1):** Independent audit caught that `/api/ops/metrics` accepted any authenticated user and scoped `mcp_personal` tokens could hit REST endpoints without scope checks. Fixed with dedicated `X-Ops-Key` / `ops` role enforcement (`403`) and strict REST rejection (`403 MCP_TOKEN_REST_FORBIDDEN`) + `422` invalid-scope rejection.
3. **>₹2,000 ConfirmLock Double-Click Bypass (V3.0.1):** Clicking Step 1 twice (`confirm_high_value_step=False`) could bypass Step 2 on both individual and group high-value checkouts. Fixed with `FOR UPDATE` locking and requiring BOTH `high_value_first_confirmed_at` AND `confirm_high_value_step=True`.
4. **FastAPI + SQLAlchemy 50-VU QueuePool Threadpool Deadlock (V3.0.1):** Under 50 VUs (150 concurrent placement attempts), holding pooled DB connections between sync auth dependency and sync route handler starved the 30-connection pool against AnyIO's 40 worker threads. Fixed by releasing read-only auth transactions immediately (`db.commit()` with `expire_on_commit=False`), sizing PG pool to `20/30`, and rolling back locked error returns — restoring 50 VUs to `0` errors / `0` duplicates.
5. **SSE DB Connection Leak & npm PostCSS Advisories (V3.0.1):** Refactored `/api/orders/{id}/stream` from holding one session for 7.5 min to short-lived per-tick sessions; patched all 4 transitive `postcss` advisories via npm `overrides` to `0` vulnerabilities.
6. **Failed Cart Modification Preview Invalidation (V2.0) & PG17→PG16 Backup Restore (V3.0):** Failed cart edits immediately invalidate prior previews; `backup_restore.sh` strips PG17 `SET transaction_timeout = 0;` for PG16 restore compatibility.

---

## 3. Likely Walkthrough Interview Questions & Grounded Answers

- **Q: How do you guarantee the LLM can never place an unauthorized order?**
  - Three independent layers: (1) `place_order` and `acknowledge_high_value` are absent from `GENIE_ALLOWED_TOOL_NAMES` / model tool schemas; (2) `invoke_mcp_tool_for_user(..., allow_place_order=False)` rejects any forged call with `FORBIDDEN_MODEL_TOOL`; (3) `place_order_service` enforces cryptographic single-use `confirmation_id`, snapshot hash match, expiry, ownership, live policy re-checks, and explicit two-step `confirm_high_value_step` above ₹2,000.
- **Q: How do chat-expressed restrictions apply if a user switches to an external MCP client?**
  - `extract_user_constraints` + `apply_chat_restrictions` persist newly declared allergens durably onto `profiles.allergens` and session diet/budget/ETA caps onto `carts.restrictions` in PostgreSQL, incrementing versions and invalidating stale previews. Both REST/Genie and `/mcp` call `compute_effective_policy` against those exact DB rows.
- **Q: How did you resolve the multi-constraint edge case caught on official eval #34 (39/40 → 40/40) without hardcoding?**
  - Intent #34 asks for `"a dessert under 150"` in Hyderabad (veg, tree-nut allergy). Hyderabad has `0` open desserts and `0` open safe dishes ≤ ₹150 (cheapest safe dish is ₹184). Previously, when BOTH dish/cuisine AND budget missed simultaneously, `search_restaurants_service` and `compute_what_if_alternatives` returned empty `alternatives: []` and `what_if_options: []`. Adding a general strictly safety-compliant lowest-cost open-city fallback + user-authorized `BUDGET_AND_CUISINE_RELAX` option surfaces real safe alternatives starting at ₹184 while keeping `count=0`, cart empty, and hard budget/diet/allergen blocks enforced (`test_d14`, `40/40` live evals, `0%` violations).
- **Q: How does the Pareto Negotiator work, and do you claim global optimality?**
  - Within each open restaurant, hard constraints filter candidates first, then bounded combinatorial search builds feasible single-restaurant combos, and `_extract_pareto_frontier` computes exact non-dominated plans across `(cost, ETA, -rating, -course_variety)`. We claim non-dominance over the searched candidate space, not global combinatorial optimality.

---

## 4. Recommended 10-Step Live Walkthrough Demo

1. Click **Try Genie Instantly (Isolated Demo Account)** on the Auth screen (or create an account) and review active SafeCart pills.
2. Open **Profile & Food Passport**: export PII-free JSON, test non-weakening import, and save an Autopilot weekday plan.
3. Ask `"Plan dinner for four under ₹1,000. Two are vegetarian and one has a dairy allergy."` — inspect Pareto trade-offs & Genie Trust badges.
4. Trigger a tight constraint (`"dosa within 8 minutes"`) — show What-If plain-English summary & explicit user-authorized action.
5. Open **Genie Shield** and run all 8 live isolated safety attacks.
6. Preview & confirm a standard order and a >₹2,000 high-value order (showing 2-step confirmation + Order Decision Receipt + live 5-stage tracking).
7. Demonstrate **Group Dining** (expiring invite, privacy-safe shared safety check, host-only checkout).
8. Open **MCP Connect**, mint a scoped read-only token, show `INSUFFICIENT_SCOPE` & REST `403`, and show `scripts/verify_mcp_apps.py` alongside live external **MCP Inspector v2.21.0** verification of all 4 tool-linked Apps (displaying raw structured results in rendered HTML).
9. Show production evidence: `/readyz`, 50-VU load test (`0` duplicates/`0` errors), backup/restore, `0` npm vulnerabilities, and green GitHub Actions CI.
10. Summarize honest limitations (simulated commerce, catalogue-declared allergens, raw structured results rendered inside MCP App HTML, untested Claude Desktop / Cursor compatibility, Render free-tier cold starts, physical mic checks).

---

## 5. Final Competition Submission Description (Exactly 3 Lines, Strictly ≤ 600 Characters)

```text
Twiggy Genie V3.0.1 is a hardened simulated AI food concierge & remote Streamable HTTP MCP server (/mcp, 10 tools, scoped tokens, 5 MCP Apps UI resources) over an unmodified 120-restaurant, 3,000-dish PostgreSQL catalogue.
Features SafeCart, ConfirmLock (2-step >₹2,000), Food Passport, Pareto Negotiator, What-If counterfactuals, Rescue reconciliation, Trust provenance, Autopilot plans, Decision Receipts & Group Dining.
Verified: 55/55 Postgres tests, 100/100 stress, 12/12 + 40/40 real-LLM evals (0% violations), 50-VU load test (0 dup/err), 0 npm vulns & green CI.
```
