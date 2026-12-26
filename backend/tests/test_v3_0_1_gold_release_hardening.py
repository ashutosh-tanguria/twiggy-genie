"""V3.0.1 Gold Release security, transaction, optimization, and portability regression tests.

Directly locks in fixes for every P0/P1/P2 defect uncovered during the independent audit:
- D01: Portable requirements.lock & explicit opentelemetry-api declaration
- D02: Operational authorization on /api/ops/metrics (401 unauth, 403 regular user, 200 ops key)
- D03: Personal MCP tokens strictly blocked from REST endpoints (prevents scope escalation)
- D04: ConfirmLock >₹2,000 double-click protection on BOTH individual & group checkout
- D05: Strict validation rejecting unknown/empty MCP scopes (HTTP 422)
- D07: Food Passport oversized payload (>16 KB), nested secret smuggling & invalid shared_diet handling
- D08: Agent telemetry recording (agent_turns_total + latency samples)
- Section 12: Independent exhaustive Pareto dominance reference verification for Genie Negotiator
"""

from __future__ import annotations

import pathlib

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.agent import approve_confirmation_action
from backend.app.agent_graph import compact_tool_result_for_llm, verify_grounded_response
from backend.app.auth import authenticate_token, create_evaluator_token
from backend.app.commerce import add_to_cart_service, preview_order_service, search_restaurants_service
from backend.app.config import PROJECT_ROOT, get_settings
from backend.app.food_passport import (
    PASSPORT_SCHEMA_VERSION,
    import_food_passport_service,
    update_food_passport_service,
)
from backend.app.groups import (
    add_group_item_service,
    approve_group_order_service,
    create_group_session_service,
    preview_group_order_service,
)
from backend.app.mcp_server import get_genie_tool_schemas
from backend.app.models import Dish, Order, Restaurant
from backend.app.observability import metrics
from backend.app.optimizer import _dominates, _extract_pareto_frontier, optimize_meal_plans_service
from backend.app.schemas import EvalTokenRequest


def test_d01_lockfile_portability_and_direct_dependencies():
    lock_text = (PROJECT_ROOT / "requirements.lock").read_text(encoding="utf-8")
    for forbidden in ("-e ", "file://", "/home/", "/Users/", "twiggy-genie=="):
        assert forbidden not in lock_text, f"Non-portable entry '{forbidden}' in requirements.lock"
    pyproject_text = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "opentelemetry-api" in pyproject_text
    assert "[build-system]" in pyproject_text
    assert pathlib.Path(PROJECT_ROOT / "Dockerfile.backend").exists()


def test_d02_ops_metrics_requires_dedicated_operational_authorization(client: TestClient, monkeypatch):
    # 1. Unauthenticated -> 401
    assert client.get("/api/ops/metrics").status_code == 401

    # 2. Ordinary evaluator / user token -> 403 Forbidden
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    r_user = client.get("/api/ops/metrics", headers={"Authorization": f"Bearer {tok}"})
    assert r_user.status_code == 403
    assert r_user.json()["detail"]["code"] == "OPS_ACCESS_DENIED"

    # 3. Wrong X-Ops-Key -> 403
    monkeypatch.setattr(get_settings(), "ops_api_key", "super-secret-ops-key-32-chars-minimum")
    r_wrong = client.get("/api/ops/metrics", headers={"X-Ops-Key": "wrong-key"})
    assert r_wrong.status_code == 403

    # 4. Valid X-Ops-Key -> 200 with healthy metrics
    r_ok = client.get("/api/ops/metrics", headers={"X-Ops-Key": "super-secret-ops-key-32-chars-minimum"})
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["ok"] is True and body["db_healthy"] is True
    assert "telemetry" in body and "cache" in body


def test_d03_d05_scoped_mcp_token_blocked_on_rest_and_invalid_scopes_rejected(client: TestClient):
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]
    user_hdr = {"Authorization": f"Bearer {tok}"}

    # Invalid scopes rejected with HTTP 422 (never silently widened to default scopes)
    bad_scope = client.post(
        "/api/mcp/tokens",
        json={"label": "Bad Scope Test", "scopes": ["admin:all", "unknown:scope"]},
        headers=user_hdr,
    )
    assert bad_scope.status_code == 422

    empty_scope = client.post(
        "/api/mcp/tokens",
        json={"label": "Empty Scope Test", "scopes": []},
        headers=user_hdr,
    )
    assert empty_scope.status_code == 422

    # Valid read-only MCP token
    minted = client.post(
        "/api/mcp/tokens",
        json={"label": "Read Only MCP", "scopes": ["catalogue:read"]},
        headers=user_hdr,
    )
    assert minted.status_code == 200
    mcp_tok = minted.json()["token"]
    mcp_hdr = {"Authorization": f"Bearer {mcp_tok}"}

    # Read-only MCP token MUST be blocked on REST endpoints (no scope escalation via REST)
    for method, path, body in (
        ("GET", "/api/profile", None),
        ("POST", "/api/cart/items", {"dish_id": "D0001", "quantity": 1}),
        ("POST", "/api/orders/approve", {"confirmation_id": "conf_fake"}),
        ("POST", "/api/mcp/tokens", {"label": "Escalate", "scopes": ["orders:place"]}),
    ):
        resp = client.request(method, path, json=body, headers=mcp_hdr)
        assert resp.status_code == 403, (method, path, resp.status_code, resp.text)
        assert resp.json()["detail"]["code"] == "MCP_TOKEN_REST_FORBIDDEN"


def test_d04_high_value_double_click_cannot_bypass_second_step_individual_and_group(
    client: TestClient, db_session: Session
):
    # --- Individual >₹2,000 double-click protection ---
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    )
    user, _ = authenticate_token(db_session, tok)
    dish = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.price >= 250)
        .order_by(Dish.price.desc())
    )
    assert dish is not None
    qty = (2200 // dish.price) + 1
    assert add_to_cart_service(db_session, user, dish.id, qty)["ok"] is True
    prev = preview_order_service(db_session, user)
    assert prev["ok"] is True and prev["requires_high_value_ack"] is True
    cid = prev["confirmation_id"]

    # Click 1 (confirm_high_value_step=False) -> requires second step, 0 orders
    s1 = approve_confirmation_action(db_session, user, cid, confirm_high_value_step=False)
    assert s1["ok"] is False and s1["code"] == "HIGH_VALUE_SECOND_CONFIRM_REQUIRED"
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0

    # Accidental duplicate Click 1 (confirm_high_value_step=False AGAIN) -> STILL blocked!
    s1_dup = approve_confirmation_action(db_session, user, cid, confirm_high_value_step=False)
    assert s1_dup["ok"] is False and s1_dup["code"] == "HIGH_VALUE_SECOND_CONFIRM_REQUIRED"
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0

    # Explicit Step 2 (confirm_high_value_step=True) -> places strictly 1 order
    s2 = approve_confirmation_action(db_session, user, cid, confirm_high_value_step=True)
    assert s2["ok"] is True
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 1

    # --- Group Dining >₹2,000 double-click protection + Idempotency-Key ---
    g_tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    )
    host, _ = authenticate_token(db_session, g_tok)
    grp = create_group_session_service(db_session, host, title="HV Group", budget_cap=5000)
    assert grp["ok"] is True
    sid = grp["session_id"]
    assert add_group_item_service(db_session, host, sid, dish_id=dish.id, quantity=qty, is_shared=True)["ok"] is True
    g_prev = preview_group_order_service(db_session, host, sid)
    assert g_prev["ok"] is True and g_prev["requires_high_value_ack"] is True
    g_cid = g_prev["confirmation_id"]

    gs1 = approve_group_order_service(db_session, host, sid, g_cid, confirm_high_value_step=False)
    assert gs1["ok"] is False and gs1["code"] == "HIGH_VALUE_SECOND_CONFIRM_REQUIRED"
    # Duplicate Step 1 click must NOT bypass Step 2
    gs1_dup = approve_group_order_service(db_session, host, sid, g_cid, confirm_high_value_step=False)
    assert gs1_dup["ok"] is False and gs1_dup["code"] == "HIGH_VALUE_SECOND_CONFIRM_REQUIRED"
    assert db_session.query(Order).filter(Order.user_id == host.id).count() == 0

    # Explicit Step 2 via REST with Idempotency-Key
    hdr = {"Authorization": f"Bearer {g_tok}", "Idempotency-Key": "grp-hv-step2-key-1"}
    r1 = client.post(
        f"/api/groups/{sid}/approve",
        json={"confirmation_id": g_cid, "confirm_high_value_step": True},
        headers=hdr,
    )
    r2 = client.post(
        f"/api/groups/{sid}/approve",
        json={"confirmation_id": g_cid, "confirm_high_value_step": True},
        headers=hdr,
    )
    assert r1.status_code == 200 and r1.json()["ok"] is True
    assert r2.status_code == 200 and r2.json()["ok"] is True
    assert r1.json()["order"]["order_id"] == r2.json()["order"]["order_id"]
    assert r2.json().get("idempotent_replay") is True
    assert db_session.query(Order).filter(Order.user_id == host.id).count() == 1


def test_d07_food_passport_oversized_nested_secret_and_invalid_diet(db_session: Session):
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=600)
    )
    user, _ = authenticate_token(db_session, tok)

    # 1. Invalid household shared_diet returns structured error (not 500)
    bad_upd = update_food_passport_service(
        db_session, user, household_preferences={"shared_diet": "keto_invalid"}
    )
    assert bad_upd["ok"] is False and bad_upd["code"] == "INVALID_SCHEMA"

    # 2. Oversized import payload (>16 KB) rejected
    big_payload = {
        "schema_version": PASSPORT_SCHEMA_VERSION,
        "hard_safety_restrictions": {"permanent_diet": "veg", "declared_allergens": ["peanut"]},
        "soft_preferences": {"default_delivery_notes": "x" * 20000},
    }
    big_res = import_food_passport_service(db_session, user, big_payload)
    assert big_res["ok"] is False and big_res["code"] == "PAYLOAD_TOO_LARGE"

    # 3. Nested secret/PII key inside soft_preferences rejected recursively
    nested_secret = {
        "schema_version": PASSPORT_SCHEMA_VERSION,
        "hard_safety_restrictions": {"permanent_diet": "veg", "declared_allergens": ["peanut"]},
        "soft_preferences": {"household_preferences": {"api_key": "sk-forged", "address": "123 St"}},
    }
    sec_res = import_food_passport_service(db_session, user, nested_secret)
    assert sec_res["ok"] is False and sec_res["code"] == "DISALLOWED_FIELDS"
    assert "api_key" in sec_res["message"] and "address" in sec_res["message"]


def test_d08_and_pareto_independent_reference_verification(client: TestClient, db_session: Session):
    # Independent exhaustive reference check for Pareto dominance
    sample_candidates = [
        {"plan_id": "p1", "total_amount": 300, "eta_minutes": 35, "avg_rating": 4.2, "courses": ["main"]},
        {"plan_id": "p2", "total_amount": 350, "eta_minutes": 40, "avg_rating": 4.0, "courses": ["main"]},  # dominated by p1
        {"plan_id": "p3", "total_amount": 420, "eta_minutes": 22, "avg_rating": 4.5, "courses": ["main", "dessert"]},
        {"plan_id": "p4", "total_amount": 450, "eta_minutes": 25, "avg_rating": 4.4, "courses": ["main"]},  # dominated by p3
        {"plan_id": "p5", "total_amount": 500, "eta_minutes": 28, "avg_rating": 4.9, "courses": ["main", "starter", "dessert"]},
    ]
    frontier = _extract_pareto_frontier([dict(c) for c in sample_candidates])
    frontier_ids = {p["plan_id"] for p in frontier}
    assert frontier_ids == {"p1", "p3", "p5"}
    # No frontier member dominates another frontier member
    for a in frontier:
        for b in frontier:
            if a is not b:
                assert not _dominates(a, b)

    # Full optimizer hard-constraint verification on real PostgreSQL catalogue
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="jain", allergens=["peanut", "dairy"], city="Bengaluru", budget=900)
    )
    user, _ = authenticate_token(db_session, tok)
    res = optimize_meal_plans_service(db_session, user, mode="complete_meal", budget=900, diners_count=2)
    assert res["ok"] is True
    for plan in res["plans"]:
        assert plan["total_amount"] <= 900
        rest_id = plan["restaurant"]["restaurant_id"]
        calc_total = 0
        for item in plan["items"]:
            d = db_session.get(Dish, item["dish_id"])
            assert d is not None
            assert d.restaurant_id == rest_id
            assert d.veg_type == "veg" and d.jain_friendly is True
            assert "peanut" not in (d.allergens or []) and "dairy" not in (d.allergens or [])
            assert item["quantity"] >= 1
            calc_total += d.price * item["quantity"]
        assert calc_total == plan["total_amount"]

    # Telemetry wiring check via deterministic Express chat turn
    metrics.reset()
    chat_resp = client.post(
        "/api/chat",
        json={"message": "view my cart", "stream": False},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert chat_resp.status_code == 200
    snap = metrics.snapshot()
    assert snap["counters"]["agent_turns_total"] >= 1
    assert snap["agent_latency"]["count"] >= 1


def test_d14_multi_constraint_near_miss_and_what_if_preserves_hard_safety(db_session: Session):
    """When BOTH dish/cuisine AND budget miss simultaneously, return safe lowest-cost near-miss & What-If options without relaxing safety."""
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=["tree_nut"], city="Hyderabad", budget=150)
    )
    user, _ = authenticate_token(db_session, tok)

    res = search_restaurants_service(db_session, user, query="dessert", max_price=150)
    assert res["ok"] is True
    assert res["count"] == 0 and res["restaurants"] == []

    nm = res["near_miss"]
    reason_codes = {r["code"] for r in nm["reasons"]}
    assert "NOT_FOUND" in reason_codes
    assert "BUDGET_EXCEEDED" in reason_codes

    alts = nm["alternatives"]
    assert len(alts) >= 1
    for alt in alts:
        assert alt["veg_type"] == "veg"
        assert "tree_nut" not in (alt.get("allergens") or [])
        assert alt["price"] > 150

    wi_opts = nm["what_if_options"]
    assert len(wi_opts) >= 1
    assert wi_opts[0]["relaxation_type"] == "BUDGET_AND_CUISINE_RELAX"
    assert wi_opts[0]["requires_user_authorization"] is True
    for d in wi_opts[0]["dishes"]:
        assert d["veg_type"] == "veg"
        assert "tree_nut" not in (d.get("allergens") or [])

    # Hard budget enforcement MUST still reject adding an over-budget near-miss dish
    blocked_add = add_to_cart_service(db_session, user, alts[0]["dish_id"], 1)
    assert blocked_add["ok"] is False
    assert blocked_add["code"] == "BUDGET_EXCEEDED"


def test_d15_ranking_accuracy_sort_by_and_unsupported_side_grounding(db_session: Session):
    """Verify sort_by ranking accuracy, get_menu rating preservation, and unsupported-side grounding check."""
    import asyncio

    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000)
    )
    user, _ = authenticate_token(db_session, tok)

    # 1. MCP search_restaurants schema exposes sort_by cleanly
    schemas = asyncio.run(get_genie_tool_schemas())
    sr_schema = next(s for s in schemas if s["name"] == "search_restaurants")
    assert "sort_by" in sr_schema["parameters"]["properties"]

    # 2. sort_by="rating" ranks highest-rated matching dish first
    by_rating = search_restaurants_service(db_session, user, query="dosa", sort_by="rating", limit=5)
    assert by_rating["ok"] is True and by_rating["count"] >= 2
    assert by_rating["applied_constraints"]["sort_by"] == "rating"
    top_ratings = [r["matching_dishes"][0]["rating"] for r in by_rating["restaurants"]]
    assert top_ratings == sorted(top_ratings, reverse=True)

    # 3. sort_by="price" ranks lowest-priced matching dish first
    by_price = search_restaurants_service(db_session, user, query="dosa", sort_by="price", limit=5)
    assert by_price["ok"] is True and by_price["count"] >= 2
    assert by_price["applied_constraints"]["sort_by"] == "price"
    top_prices = [r["matching_dishes"][0]["price"] for r in by_price["restaurants"]]
    assert top_prices == sorted(top_prices)

    # 4. compact_tool_result_for_llm preserves dish rating on get_menu
    compact_menu = compact_tool_result_for_llm(
        "get_menu",
        {
            "ok": True,
            "restaurant": {"restaurant_id": "R001", "name": "Test Rest", "cuisine": "South Indian", "rating": 4.5, "eta_minutes": 25},
            "dish_count": 1,
            "dishes": [
                {
                    "dish_id": "D0001",
                    "name": "Masala Dosa",
                    "price": 180,
                    "veg_type": "veg",
                    "spice_level": 2,
                    "eta_minutes": 25,
                    "rating": 4.8,
                    "allergens": [],
                }
            ],
            "blocked_counts": {},
        },
    )
    assert compact_menu["dishes"][0]["rating"] == 4.8

    # 5. verify_grounded_response flags unsupported side claims not in dish names, while allowing genuine dish names
    flagged_txt, flagged_notes = verify_grounded_response(
        "I recommend Veg Biryani (D0001) — it comes with raita and mirchi ka salan!",
        latest_order=None,
        latest_preview=None,
        recent_order_ids=set(),
        known_dish_ids={"D0001"},
        known_dish_names={"Veg Biryani"},
    )
    assert any(n.startswith("UNSUPPORTED_SIDE_CLAIM_FLAGGED:") for n in flagged_notes)
    assert "does not specify included sides" in flagged_txt

    clean_txt, clean_notes = verify_grounded_response(
        "I recommend Idli Sambar (D0002) — served with sambar as listed in its name.",
        latest_order=None,
        latest_preview=None,
        recent_order_ids=set(),
        known_dish_ids={"D0002"},
        known_dish_names={"Idli Sambar"},
    )
    assert not any(n.startswith("UNSUPPORTED_SIDE_CLAIM_FLAGGED:") for n in clean_notes)
    assert "does not specify included sides" not in clean_txt
