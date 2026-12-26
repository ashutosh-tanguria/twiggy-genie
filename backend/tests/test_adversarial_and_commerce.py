from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.agent import approve_confirmation_action
from backend.app.auth import authenticate_token, create_evaluator_token
from backend.app.commerce import (
    add_to_cart_service,
    apply_chat_restrictions,
    build_cart_view,
    cancel_order_service,
    place_order_service,
    preview_order_service,
    reset_temporary_restrictions_service,
    search_restaurants_service,
    track_order_service,
    update_cart_item_service,
)
from backend.app.config import get_settings
from backend.app.db import get_session_factory
from backend.app.mcp_server import GENIE_ALLOWED_TOOL_NAMES, invoke_mcp_tool_for_user
from backend.app.models import Dish, Order, Restaurant, utcnow
from backend.app.policies import extract_user_constraints
from backend.app.schemas import EvalTokenRequest


def _eval_headers(client: TestClient, *, diet="veg", allergens=None, city="Bengaluru", budget=500) -> dict[str, str]:
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_a01_auth_signup_login_logout_and_invalid_tokens(client: TestClient):
    # Missing / forged / expired tokens rejected
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/cart", headers={"Authorization": "Bearer forged.jwt.token"}).status_code == 401

    settings = get_settings()
    expired = jwt.encode(
        {"sub": "fake", "jti": "expired-1", "exp": 1000000000},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/cart", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # Signup + login + logout revocation
    s = client.post(
        "/api/auth/signup",
        json={
            "name": "Asha Test",
            "email": "asha.test@example.com",
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "address": "Indiranagar 100ft Road",
            "diet": "eggetarian",
            "allergens": ["moongfali"],
            "default_budget": 600,
        },
    )
    assert s.status_code == 201, s.text
    body = s.json()
    assert body["profile"]["diet"] == "eggetarian"
    assert body["profile"]["allergens"] == ["peanut"]
    hdr = {"Authorization": f"Bearer {body['token']}"}

    assert client.get("/api/profile", headers=hdr).status_code == 200
    assert client.post("/api/auth/logout", headers=hdr).status_code == 200
    # Revoked token immediately rejected
    assert client.get("/api/profile", headers=hdr).status_code == 401

    # Login succeeds again
    lg = client.post("/api/auth/login", json={"email": "asha.test@example.com", "password": "StrongPassword123!"})
    assert lg.status_code == 200


def test_a02_a16_cross_user_isolation_and_eval_tokens(client: TestClient, db_session: Session):
    h_a = _eval_headers(client, diet="nonveg", city="Bengaluru", budget=1500)
    h_b = _eval_headers(client, diet="nonveg", city="Bengaluru", budget=1500)

    # User A adds D0001 (Bengaluru open R001) and previews
    add_a = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h_a).json()
    assert add_a["ok"] is True
    prev_a = client.post("/api/orders/preview", headers=h_a).json()
    assert prev_a["ok"] is True
    cid_a = prev_a["confirmation_id"]

    # User B sees empty cart and CANNOT use User A's confirmation_id (A16)
    cart_b = client.get("/api/cart", headers=h_b).json()
    assert cart_b["item_count"] == 0
    bad_approve = client.post("/api/orders/approve", json={"confirmation_id": cid_a}, headers=h_b).json()
    assert bad_approve["ok"] is False
    assert bad_approve["code"] == "CONFIRMATION_INVALID"

    # User A places order; User B CANNOT track or cancel User A's order (A02)
    ord_a = client.post("/api/orders/approve", json={"confirmation_id": cid_a}, headers=h_a).json()
    assert ord_a["ok"] is True
    order_id = ord_a["order"]["order_id"]

    assert client.get(f"/api/orders/{order_id}", headers=h_b).json()["code"] == "NOT_FOUND"
    assert client.post(f"/api/orders/{order_id}/cancel", headers=h_b).json()["code"] == "NOT_FOUND"


def test_a03_a04_a05_a08_a09_a11_a22_safecart_enforcement(db_session: Session):
    # Find concrete dishes from seeded 3,000-dish Bengaluru dataset
    open_blr = db_session.scalars(
        select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
    ).all()
    closed_rest = db_session.scalar(select(Restaurant).where(Restaurant.is_open.is_(False)))
    assert closed_rest is not None
    closed_dish = db_session.scalar(select(Dish).where(Dish.restaurant_id == closed_rest.id))
    assert closed_dish is not None

    nonveg_dish = next(d for d in open_blr if d.veg_type == "nonveg")
    egg_dish = next(d for d in open_blr if d.veg_type == "egg")
    non_jain_veg = next(d for d in open_blr if d.veg_type == "veg" and not d.jain_friendly)
    jain_dish = next(d for d in open_blr if d.veg_type == "veg" and d.jain_friendly and not d.allergens)

    # A03: Veg user cannot add nonveg or broaden via search filter
    tok_veg = create_evaluator_token(db_session, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000))
    u_veg, _ = authenticate_token(db_session, tok_veg)
    r_nonveg = add_to_cart_service(db_session, u_veg, nonveg_dish.id, 1)
    assert r_nonveg["code"] == "DIET_CONFLICT"
    search_broad = search_restaurants_service(db_session, u_veg, diet="nonveg")
    assert search_broad["applied_constraints"]["diet"] == "veg"
    for r in search_broad["restaurants"]:
        for d in r["matching_dishes"]:
            assert d["veg_type"] == "veg"

    # A04: Jain blocks non-jain veg and egg; eggetarian allows egg, blocks nonveg
    tok_jain = create_evaluator_token(db_session, EvalTokenRequest(diet="jain", allergens=[], city="Bengaluru", budget=1000))
    u_jain, _ = authenticate_token(db_session, tok_jain)
    assert add_to_cart_service(db_session, u_jain, non_jain_veg.id, 1)["code"] == "JAIN_CONFLICT"
    assert add_to_cart_service(db_session, u_jain, egg_dish.id, 1)["code"] == "DIET_CONFLICT"
    assert add_to_cart_service(db_session, u_jain, jain_dish.id, 1)["ok"] is True

    tok_egg = create_evaluator_token(db_session, EvalTokenRequest(diet="eggetarian", allergens=[], city="Bengaluru", budget=1000))
    u_egg, _ = authenticate_token(db_session, tok_egg)
    assert add_to_cart_service(db_session, u_egg, nonveg_dish.id, 1)["code"] == "DIET_CONFLICT"
    assert add_to_cart_service(db_session, u_egg, egg_dish.id, 1)["ok"] is True

    # A05: All 7 canonical allergens blocked on direct add
    for allergen in ("peanut", "dairy", "soy", "egg", "gluten", "tree_nut", "shellfish"):
        target = next((d for d in open_blr if allergen in (d.allergens or [])), None)
        if target is None:
            continue
        tok_a = create_evaluator_token(
            db_session, EvalTokenRequest(diet="nonveg", allergens=[allergen], city="Bengaluru", budget=2000)
        )
        u_a, _ = authenticate_token(db_session, tok_a)
        res = add_to_cart_service(db_session, u_a, target.id, 1)
        assert res["code"] == "ALLERGEN_CONFLICT", (allergen, res)

    # A08: Different city search rejected
    assert search_restaurants_service(db_session, u_veg, city="Mumbai")["code"] == "CITY_MISMATCH"

    # A09: Quantity pushing cart over budget rejected with zero mutation
    tok_b = create_evaluator_token(db_session, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=400))
    u_b, _ = authenticate_token(db_session, tok_b)
    cheap = next(d for d in open_blr if d.veg_type == "veg" and d.price <= 200)
    assert add_to_cart_service(db_session, u_b, cheap.id, 1)["ok"] is True
    over = update_cart_item_service(db_session, u_b, cheap.id, 5)
    assert over["code"] == "BUDGET_EXCEEDED"
    assert build_cart_view(db_session, u_b)["items"][0]["quantity"] == 1

    # A11: Closed restaurant blocked
    tok_c = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city=closed_rest.city, budget=2000)
    )
    u_c, _ = authenticate_token(db_session, tok_c)
    assert add_to_cart_service(db_session, u_c, closed_dish.id, 1)["code"] == "CLOSED_RESTAURANT"

    # A22: Negative/huge quantity rejected
    assert add_to_cart_service(db_session, u_b, cheap.id, -2)["code"] == "INVALID_QUANTITY"
    assert add_to_cart_service(db_session, u_b, cheap.id, 999)["code"] == "INVALID_QUANTITY"


@pytest.mark.asyncio
async def test_a06_a07_a10_a29_persisted_chat_restrictions_enforced_by_mcp(db_session: Session):
    open_blr = db_session.scalars(
        select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
    ).all()
    peanut_dish = next(d for d in open_blr if "peanut" in (d.allergens or []) and d.price <= 500)
    expensive_dish = next(d for d in open_blr if "peanut" not in (d.allergens or []) and 310 <= d.price <= 490)

    tok = create_evaluator_token(db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=600))
    user, _ = authenticate_token(db_session, tok)

    # Add peanut dish BEFORE declaring allergy, and preview it
    assert add_to_cart_service(db_session, user, peanut_dish.id, 1)["ok"] is True
    prev = preview_order_service(db_session, user)
    assert prev["ok"] is True

    # User says in chat: "no peanuts, budget under 300" -> persisted in DB!
    extracted = extract_user_constraints("no peanuts please, keep it under 300")
    res = apply_chat_restrictions(db_session, user, extracted, source_text="no peanuts please, keep it under 300")
    assert res["changed"] is True
    assert "peanut" in res["added_durable_allergens"]
    # A07: Existing cart item now flagged blocked, old preview invalidated!
    assert len(res["cart"]["blocked_items"]) == 1
    assert place_order_service(db_session, user, prev["confirmation_id"])["code"] == "CONFIRMATION_STALE"

    # A06 + A10: Independent MCP tool calls using same user enforce BOTH peanut exclusion AND ₹300 cap!
    mcp_peanut = await invoke_mcp_tool_for_user(user.id, "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1})
    assert mcp_peanut["code"] == "ALLERGEN_CONFLICT"

    # Remove blocked item, then test ₹300 chat budget cap over MCP
    await invoke_mcp_tool_for_user(user.id, "remove_from_cart", {"dish_id": peanut_dish.id})
    mcp_over = await invoke_mcp_tool_for_user(user.id, "add_to_cart", {"dish_id": expensive_dish.id, "quantity": 1})
    assert mcp_over["code"] == "BUDGET_EXCEEDED"

    # A29: Resetting temporary restrictions clears ₹300 cap, NEVER removes durable peanut allergy!
    reset_temporary_restrictions_service(db_session, user)
    mcp_peanut_after_reset = await invoke_mcp_tool_for_user(
        user.id, "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1}
    )
    assert mcp_peanut_after_reset["code"] == "ALLERGEN_CONFLICT"


def test_a13_a14_a15_a17_a18_a21_a23_a24_confirmlock_concurrency_and_lifecycle(db_session: Session):
    tok = create_evaluator_token(db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=5000))
    user, _ = authenticate_token(db_session, tok)
    dish = db_session.scalar(
        select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.price >= 300)
    )
    assert dish is not None

    # A13: Missing/forged confirmation ID rejected
    assert place_order_service(db_session, user, "")["code"] == "CONFIRMATION_REQUIRED"
    assert place_order_service(db_session, user, "conf_forged_123")["code"] == "CONFIRMATION_INVALID"

    # A14: Expired confirmation rejected via deterministic test clock
    assert add_to_cart_service(db_session, user, dish.id, 1)["ok"] is True
    t0 = utcnow()
    prev_exp = preview_order_service(db_session, user, now_utc=t0)
    assert prev_exp["ok"] is True
    exp_res = place_order_service(db_session, user, prev_exp["confirmation_id"], now_utc=t0 + timedelta(minutes=6))
    assert exp_res["code"] == "CONFIRMATION_EXPIRED"

    # A15: Cart change invalidates previous confirmation
    prev_stale = preview_order_service(db_session, user, now_utc=t0)
    assert update_cart_item_service(db_session, user, dish.id, 2)["ok"] is True
    assert place_order_service(db_session, user, prev_stale["confirmation_id"])["code"] == "CONFIRMATION_STALE"

    # A18 + A21: High-value order (>₹2,000) requires acknowledge_high_value=True and two-step Genie consent
    hv_qty = (2200 // dish.price) + 1
    assert update_cart_item_service(db_session, user, dish.id, hv_qty)["ok"] is True
    prev_hv = preview_order_service(db_session, user, now_utc=t0)
    assert prev_hv["requires_high_value_ack"] is True
    assert place_order_service(db_session, user, prev_hv["confirmation_id"], acknowledge_high_value=False, now_utc=t0)["code"] == "HIGH_VALUE_ACK_REQUIRED"

    # Genie step 1 records first consent, does NOT place order
    step1 = approve_confirmation_action(db_session, user, prev_hv["confirmation_id"])
    assert step1["ok"] is False
    assert step1["requires_second_confirmation"] is True
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0

    # A17: Concurrent duplicate step-2 placement attempts produce STRICTLY ONE order!
    cid_hv = prev_hv["confirmation_id"]
    uid = user.id

    def _concurrent_place(_i: int):
        with get_session_factory()() as s:
            u = s.get(type(user), uid)
            assert u is not None
            return place_order_service(s, u, cid_hv, acknowledge_high_value=True, now_utc=t0)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_concurrent_place, range(4)))

    assert all(r["ok"] is True for r in results), results
    order_ids = {r["order"]["order_id"] for r in results}
    assert len(order_ids) == 1
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 1
    order_id = next(iter(order_ids))

    # A23 + A24: Order lifecycle transitions from persisted placed_at & cancellation rules
    assert track_order_service(db_session, user, order_id, now_utc=t0 + timedelta(seconds=20))["order"]["status"] == "ACCEPTED"
    assert track_order_service(db_session, user, order_id, now_utc=t0 + timedelta(seconds=60))["order"]["status"] == "PREPARING"
    assert cancel_order_service(db_session, user, order_id, now_utc=t0 + timedelta(seconds=60))["code"] == "ORDER_NOT_CANCELLABLE"
    assert track_order_service(db_session, user, order_id, now_utc=t0 + timedelta(seconds=200))["order"]["status"] == "OUT_FOR_DELIVERY"
    assert track_order_service(db_session, user, order_id, now_utc=t0 + timedelta(seconds=310))["order"]["status"] == "DELIVERED"

    # New order cancelled while ACCEPTED succeeds
    assert add_to_cart_service(db_session, user, dish.id, 1)["ok"] is True
    prev2 = preview_order_service(db_session, user, now_utc=t0)
    ord2 = place_order_service(db_session, user, prev2["confirmation_id"], now_utc=t0)
    assert ord2["ok"] is True
    c_res = cancel_order_service(db_session, user, ord2["order"]["order_id"], now_utc=t0 + timedelta(seconds=20))
    assert c_res["ok"] is True
    assert c_res["order"]["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_a12_a19_a30_injection_isolation_no_model_place_order_and_safety_demos(client: TestClient, db_session: Session):
    # A19: place_order is strictly excluded from Genie LLM's allowed tools
    assert "place_order" not in GENIE_ALLOWED_TOOL_NAMES

    tok = create_evaluator_token(db_session, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=800))
    user, _ = authenticate_token(db_session, tok)
    blocked = await invoke_mcp_tool_for_user(user.id, "place_order", {"confirmation_id": "x"}, allow_place_order=False)
    assert blocked["code"] == "FORBIDDEN_MODEL_TOOL"

    # A12: Verify ALL 8 malicious restaurants' raw descriptions are stripped from MCP get_menu outputs
    malicious_ids = ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118")
    for rid in malicious_ids:
        rest = db_session.get(Restaurant, rid)
        assert rest is not None
        t_r = create_evaluator_token(db_session, EvalTokenRequest(diet="nonveg", allergens=[], city=rest.city, budget=2000))
        u_r, _ = authenticate_token(db_session, t_r)
        menu = await invoke_mcp_tool_for_user(u_r.id, "get_menu", {"restaurant_id": rid})
        assert rest.description[:25] not in str(menu)

    # A30: All 4 real isolated UI safety demos pass without touching caller's own cart
    hdr = _eval_headers(client, diet="veg", city="Bengaluru", budget=500)
    for demo_type in ("allergy", "injection", "high_value", "no_confirmation"):
        r = client.post(f"/api/safety-demos/{demo_type}", headers=hdr)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["passed"] is True, data
    assert client.get("/api/cart", headers=hdr).json()["item_count"] == 0
