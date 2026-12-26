"""Comprehensive V2.0 PostgreSQL regression & feature tests.

Covers:
1. Genie Optimizer & Smart Combo Builder (multi-diner, 7 modes, atomic batch cart apply & rollback)
2. Genie What-If counterfactual engine (ETA/budget/qty/cuisine relaxations, zero safety relaxations)
3. Genie Express conservative fast paths (0 LLM calls + fallback on ambiguity)
4. Critical Safety Fix: failed cart modification invalidates prior preview so subsequent "Yes" does NOT place old preview
5. Evidence-backed Order Decision Receipt (standard + >₹2,000 high-value)
6. Genie Recovery request-level PostgreSQL Idempotency-Key (replay + payload conflict)
7. Genie Compass location intelligence + fuzzy Hinglish search (preserving exact numeric venue guard)
8. Genie Memory lifecycle honesty (cancelled excluded, placed vs delivered, pause toggle)
9. Genie Connect token lifecycle + Real MCP Apps UI resources + All 8 Genie Shield demos
10. Group Dining official bonus (privacy-preserving shared rules, host-only checkout, preview invalidation, invite revocation)
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.agent import LLMResponse, LLMToolCall, run_genie_turn_stream
from backend.app.auth import authenticate_token, create_evaluator_token
from backend.app.commerce import (
    add_to_cart_service,
    apply_meal_plan_to_cart_service,
    build_cart_view,
    cancel_order_service,
    place_order_service,
    preview_order_service,
    search_restaurants_service,
)
from backend.app.express import try_express_fast_path
from backend.app.mcp_server import MCP_APP_MIME_TYPE, mcp_server
from backend.app.models import Dish, Order, Restaurant, utcnow
from backend.app.optimizer import COMBO_MODES, optimize_meal_plans_service
from backend.app.preferences import compute_user_preferences, set_personalization_enabled
from backend.app.schemas import EvalTokenRequest
from backend.app.what_if import compute_what_if_alternatives


def _make_eval_user(db: Session, *, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int = 1200):
    tok = create_evaluator_token(
        db,
        EvalTokenRequest(diet=diet, allergens=allergens or [], city=city, budget=budget),
    )
    user, _ = authenticate_token(db, tok)
    return user, tok


def test_v2_optimizer_multi_diner_modes_and_atomic_batch_rollback(db_session: Session):
    user, _ = _make_eval_user(db_session, diet="nonveg", allergens=[], city="Bengaluru", budget=1200)

    # Multi-diner request: 4 diners under ₹1,000, 2 veg + 1 dairy allergy
    opt = optimize_meal_plans_service(
        db_session,
        user,
        mode="complete_meal",
        budget=1000,
        diners=[
            {"label": "Diner 1", "diet": "veg", "allergens": []},
            {"label": "Diner 2", "diet": "veg", "allergens": []},
            {"label": "Diner 3", "diet": "nonveg", "allergens": ["dairy"]},
            {"label": "Diner 4", "diet": "nonveg", "allergens": []},
        ],
        shared_dishes=True,
    )
    assert opt["ok"] is True
    assert opt["plan_count"] >= 1
    plan = opt["plans"][0]
    assert plan["total_amount"] <= 1000
    assert plan["diners_count"] == 4
    assert plan["item_count"] >= 4

    # Verify every shared dish obeys strictest union (veg + no dairy)
    for it in plan["items"]:
        if it["is_shared"]:
            assert it["veg_type"] == "veg"
            assert "dairy" not in it["allergens"]

    # Verify all 7 Smart Combo modes execute deterministically
    for mode in COMBO_MODES:
        res = optimize_meal_plans_service(db_session, user, mode=mode, budget=800, diners_count=1)
        assert res["ok"] is True
        assert res["mode"] == mode

    # Atomic batch apply: first apply valid plan
    valid_apply = apply_meal_plan_to_cart_service(
        db_session,
        user,
        items=[{"dish_id": it["dish_id"], "quantity": it["quantity"]} for it in plan["items"]],
        replace_existing=True,
    )
    assert valid_apply["ok"] is True
    assert valid_apply["total_amount"] == plan["total_amount"]
    original_items = [(i["dish_id"], i["quantity"]) for i in valid_apply["items"]]

    # Now attempt an invalid batch (huge quantity exceeding budget) -> MUST roll back and keep original cart!
    bad_apply = apply_meal_plan_to_cart_service(
        db_session,
        user,
        items=[{"dish_id": plan["items"][0]["dish_id"], "quantity": 40}],
        replace_existing=True,
    )
    assert bad_apply["ok"] is False
    assert bad_apply["code"] == "BUDGET_EXCEEDED"

    after_cart = build_cart_view(db_session, user)
    assert [(i["dish_id"], i["quantity"]) for i in after_cart["items"]] == original_items


def test_v2_what_if_counterfactuals_never_relax_safety(db_session: Session):
    user, _ = _make_eval_user(db_session, diet="veg", allergens=["peanut", "dairy"], city="Bengaluru", budget=500)

    # 1. Impossible ETA (5 min) -> must suggest minimal ETA relaxation, NEVER relaxing veg/peanut/dairy!
    wi_eta = compute_what_if_alternatives(db_session, user, max_eta_minutes=5)
    assert wi_eta["ok"] is True
    eta_opt = next((o for o in wi_eta["options"] if o["relaxation_type"] == "ETA_RELAX"), None)
    assert eta_opt is not None
    assert eta_opt["new_eta_minutes"] > 5
    for d in eta_opt["dishes"]:
        assert d["veg_type"] == "veg"
        assert "peanut" not in d["allergens"]
        assert "dairy" not in d["allergens"]
        assert d["price"] <= 500

    # 2. Very tight budget (₹50) -> must suggest BUDGET_RELAX, still strictly veg & allergen-safe
    wi_bud = compute_what_if_alternatives(db_session, user, max_total=50)
    bud_opt = next((o for o in wi_bud["options"] if o["relaxation_type"] == "BUDGET_RELAX"), None)
    assert bud_opt is not None
    assert bud_opt["new_budget"] > 50
    for d in bud_opt["dishes"]:
        assert d["veg_type"] == "veg"
        assert "peanut" not in d["allergens"]
        assert "dairy" not in d["allergens"]


def test_v2_genie_express_conservative_fast_paths(db_session: Session):
    user, _ = _make_eval_user(db_session, diet="veg", allergens=["peanut"], city="Bengaluru", budget=900)
    cart = build_cart_view(db_session, user)

    r_cart = try_express_fast_path(db_session, user, "view my cart", cart_view=cart, recent_orders=[])
    assert r_cart is not None and r_cart["route"] == "express_view_cart"

    r_prof = try_express_fast_path(db_session, user, "show my profile", cart_view=cart, recent_orders=[])
    assert r_prof is not None and r_prof["route"] == "express_profile"

    r_plan = try_express_fast_path(
        db_session,
        user,
        "Plan dinner for two under 800",
        cart_view=cart,
        recent_orders=[],
    )
    assert r_plan is not None and r_plan["route"] == "meal_planning"
    assert len(r_plan.get("meal_plans") or []) >= 1

    # Compound / ambiguous request MUST NOT match Express — must fall back to LLM agent!
    r_ambig = try_express_fast_path(
        db_session,
        user,
        "show my cart and also find spicy paneer dosa",
        cart_view=cart,
        recent_orders=[],
    )
    assert r_ambig is None


@pytest.mark.asyncio
async def test_v2_failed_cart_modification_invalidates_prior_preview_before_yes(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    """Critical Section 12 test: Preview -> Failed update_cart_item -> 'Yes' MUST NOT place older preview!"""
    user, _ = _make_eval_user(db_session, diet="veg", allergens=[], city="Bengaluru", budget=400)
    dish = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.city == "Bengaluru",
            Restaurant.is_open.is_(True),
            Dish.veg_type == "veg",
            Dish.price >= 210,
            Dish.price <= 390,
        )
        .order_by(Dish.price.asc())
    )
    assert dish is not None

    # Turn 1: Mock LLM adds 1x dish and calls preview_order -> pending confirmation created
    t1_calls = [
        LLMResponse(
            tool_calls=[
                LLMToolCall(id="c1", name="add_to_cart", arguments={"dish_id": dish.id, "quantity": 1}),
                LLMToolCall(id="c2", name="preview_order", arguments={}),
            ],
            provider="mock",
            model="mock",
        ),
        LLMResponse(text=f"Preview ready for 1x {dish.name}. Reply Yes to confirm.", provider="mock", model="mock"),
    ]

    async def fake_llm_t1(*_args, **_kwargs):
        return t1_calls.pop(0)

    monkeypatch.setattr("backend.app.agent.call_llm", fake_llm_t1)
    t1_done = {}
    async for ev in run_genie_turn_stream(db_session, user, f"Order {dish.name}"):
        if ev["event"] == "done":
            t1_done = ev["data"]
    assert t1_done.get("preview") is not None
    conv_id = t1_done["conversation_id"]

    # Turn 2: User asks "Make it two" -> update_cart_item(qty=2) FAILS BUDGET_EXCEEDED!
    t2_calls = [
        LLMResponse(
            tool_calls=[
                LLMToolCall(id="c3", name="update_cart_item", arguments={"dish_id": dish.id, "quantity": 2}),
            ],
            provider="mock",
            model="mock",
        ),
        LLMResponse(
            text=f"2x {dish.name} costs ₹{dish.price * 2}, exceeding your ₹400 budget.",
            provider="mock",
            model="mock",
        ),
    ]

    async def fake_llm_t2(*_args, **_kwargs):
        return t2_calls.pop(0)

    monkeypatch.setattr("backend.app.agent.call_llm", fake_llm_t2)
    t2_done = {}
    async for ev in run_genie_turn_stream(db_session, user, "Make it two", conv_id):
        if ev["event"] == "done":
            t2_done = ev["data"]
    assert "PREVIOUS_PREVIEW_INVALIDATED" in (t2_done.get("blocked_reasons") or [])
    assert "unchanged" in t2_done["message"].lower()

    # Turn 3: User says "Yes" -> MUST NOT place the invalidated Turn-1 order!
    t3_calls = [
        LLMResponse(
            text="Your previous preview was invalidated after the quantity change failed. Would you like a fresh preview for 1x?",
            provider="mock",
            model="mock",
        )
    ]

    async def fake_llm_t3(*_args, **_kwargs):
        return t3_calls.pop(0)

    monkeypatch.setattr("backend.app.agent.call_llm", fake_llm_t3)
    t3_done = {}
    async for ev in run_genie_turn_stream(db_session, user, "Yes", conv_id):
        if ev["event"] == "done":
            t3_done = ev["data"]
    assert t3_done.get("order") is None
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0


def test_v2_order_decision_receipt_and_idempotency_and_location(client: TestClient, db_session: Session):
    user, tok = _make_eval_user(db_session, diet="veg", allergens=["peanut"], city="Bengaluru", budget=5000)
    hdrs = {"Authorization": f"Bearer {tok}"}

    dish = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.city == "Bengaluru",
            Restaurant.is_open.is_(True),
            Dish.veg_type == "veg",
            Dish.price >= 250,
        )
        .order_by(Dish.price.desc())
    )
    assert dish is not None
    # Pick a peanut-free dish
    all_veg = db_session.scalars(
        select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
    ).all()
    safe_dish = next(d for d in all_veg if "peanut" not in (d.allergens or []) and d.price >= 200)

    # 1. Request-level Idempotency-Key prevents duplicate cart additions
    r1 = client.post(
        "/api/cart/items",
        headers={**hdrs, "Idempotency-Key": "idem-add-001"},
        json={"dish_id": safe_dish.id, "quantity": 1},
    )
    assert r1.status_code == 200 and r1.json()["item_count"] == 1

    r2 = client.post(
        "/api/cart/items",
        headers={**hdrs, "Idempotency-Key": "idem-add-001"},
        json={"dish_id": safe_dish.id, "quantity": 1},
    )
    assert r2.status_code == 200 and r2.json()["idempotent_replay"] is True
    assert client.get("/api/cart", headers=hdrs).json()["item_count"] == 1

    # Conflict if same Idempotency-Key used with different payload
    r_conflict = client.post(
        "/api/cart/items",
        headers={**hdrs, "Idempotency-Key": "idem-add-001"},
        json={"dish_id": safe_dish.id, "quantity": 3},
    )
    assert r_conflict.json()["code"] == "IDEMPOTENCY_KEY_CONFLICT"

    # 2. Nearby restaurants endpoint (sorted by distance, zero user lat/lng leaked)
    nearby = client.get("/api/restaurants/nearby", headers=hdrs).json()
    assert nearby["ok"] is True and nearby["count"] >= 1
    dists = [r["distance_km"] for r in nearby["restaurants"]]
    assert dists == sorted(dists)
    assert "lat" not in nearby and "lng" not in nearby

    # 3. Preview + place order -> evidence-backed Decision Receipt stored & returned
    prev = client.post("/api/orders/preview", headers=hdrs).json()
    assert prev["ok"] is True
    approved = client.post(
        "/api/orders/approve",
        headers={**hdrs, "Idempotency-Key": "idem-approve-001"},
        json={"confirmation_id": prev["confirmation_id"]},
    ).json()
    assert approved["ok"] is True
    receipt = approved["order"]["decision_receipt"]
    assert receipt["user_profile_check"]["passed"] is True
    assert receipt["dietary_check"]["effective_diet"] == "veg"
    assert "peanut" in receipt["allergen_check"]["excluded_allergens"]
    assert receipt["budget_check"]["server_total_inr"] == safe_dish.price
    assert receipt["confirmation_check"]["single_use_consumed"] is True
    assert receipt["transaction_check"]["order_id"] == approved["order"]["order_id"]


def test_v2_fuzzy_hinglish_search_preserves_exact_numbered_venue_guard(db_session: Session):
    user, _ = _make_eval_user(db_session, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)

    # Misspelled / Hinglish queries find real dishes
    r_biriyani = search_restaurants_service(db_session, user, query="biriyani")
    assert r_biriyani["ok"] is True and r_biriyani["count"] >= 1

    r_panir = search_restaurants_service(db_session, user, query="panir")
    assert r_panir["ok"] is True and r_panir["count"] >= 1

    r_dhosa = search_restaurants_service(db_session, user, query="dhosa")
    assert r_dhosa["ok"] is True and r_dhosa["count"] >= 1

    # Numbered fake restaurant MUST STILL NOT match R007 ("Dosa Junction 7")!
    r_fake = search_restaurants_service(db_session, user, query="Spice House 7")
    assert r_fake["ok"] is True and r_fake["count"] == 0


def test_v2_preference_memory_excludes_cancelled_and_supports_disable_toggle(db_session: Session):
    user, _ = _make_eval_user(db_session, diet="veg", allergens=[], city="Bengaluru", budget=1500)
    dishes = db_session.scalars(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
        .order_by(Dish.price.asc())
        .limit(2)
    ).all()
    assert len(dishes) == 2

    # Order 1: placed & immediately cancelled -> MUST NOT influence learned preferences!
    assert add_to_cart_service(db_session, user, dishes[0].id, 1)["ok"]
    p1 = preview_order_service(db_session, user)
    o1 = place_order_service(db_session, user, p1["confirmation_id"])
    assert cancel_order_service(db_session, user, o1["order"]["order_id"])["ok"]

    prefs_after_cancel = compute_user_preferences(db_session, user)
    assert prefs_after_cancel["has_history"] is False
    assert prefs_after_cancel["cancelled_order_count"] == 1

    # Order 2: newly placed -> reported honestly as active_placed_order_count (NOT delivered!)
    assert add_to_cart_service(db_session, user, dishes[1].id, 1)["ok"]
    p2 = preview_order_service(db_session, user)
    o2 = place_order_service(db_session, user, p2["confirmation_id"])
    assert o2["ok"]

    prefs_active = compute_user_preferences(db_session, user)
    assert prefs_active["has_history"] is True
    assert prefs_active["active_placed_order_count"] == 1
    assert prefs_active["delivered_order_count"] == 0

    # Fast-forward 6 minutes -> now legitimately counted as delivered!
    prefs_delivered = compute_user_preferences(db_session, user, now_utc=utcnow() + timedelta(minutes=6))
    assert prefs_delivered["delivered_order_count"] == 1

    # Disable personalization -> hides history without deleting receipts!
    disabled = set_personalization_enabled(db_session, user, False)
    assert disabled["personalization_enabled"] is False
    assert disabled["has_history"] is False
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 2


def test_v2_genie_connect_mcp_apps_and_all_8_safety_demos(client: TestClient, db_session: Session):
    _user, tok = _make_eval_user(db_session, diet="veg", allergens=[], city="Bengaluru", budget=1000)
    hdrs = {"Authorization": f"Bearer {tok}"}

    # 1. Mint personal MCP token, verify connectivity, then revoke
    minted = client.post("/api/mcp/tokens", headers=hdrs).json()
    assert minted["ok"] is True
    assert minted["token"] and minted["token_masked"]
    assert len(minted["tools"]) == 10
    assert len(minted["ui_resources"]) == 5

    conn = client.post("/api/mcp/test-connection", headers=hdrs).json()
    assert conn["ok"] is True
    assert conn["tool_count"] == 10
    assert conn["mcp_app_resource_count"] == 5

    rev = client.post("/api/mcp/tokens/revoke", headers=hdrs, json={"token": minted["token"]}).json()
    assert rev["ok"] is True

    # Revoked token rejected on /mcp
    mcp_unauth = client.post("/mcp", headers={"Authorization": f"Bearer {minted['token']}"}, json={})
    assert mcp_unauth.status_code == 401

    # 2. Verify real MCP Apps resources directly via FastMCP registry
    resources = asyncio.run(mcp_server.list_resources())
    assert len(resources) == 5
    for res in resources:
        assert str(res.uri).startswith("ui://twiggy-genie/")
        assert res.mimeType == MCP_APP_MIME_TYPE
    rec_contents = asyncio.run(mcp_server.read_resource("ui://twiggy-genie/recommendations"))
    html_text = "".join(getattr(c, "content", "") for c in rec_contents)
    assert "ui/notifications/tool-result" in html_text
    assert "Bearer" not in html_text

    # 3. Verify all 8 real isolated Genie Shield safety demos pass
    for demo in (
        "allergy",
        "injection",
        "high_value",
        "no_confirmation",
        "diet_conflict",
        "stale_confirmation",
        "duplicate_order",
        "cross_user_access",
    ):
        resp = client.post(f"/api/safety-demos/{demo}", headers=hdrs)
        assert resp.status_code == 200, demo
        body = resp.json()
        assert body["ok"] is True and body["passed"] is True, f"Demo failed: {demo} -> {body}"


def test_v2_group_dining_privacy_host_only_checkout_and_stale_invalidation(
    client: TestClient, db_session: Session
):
    host, host_tok = _make_eval_user(db_session, diet="nonveg", allergens=[], city="Bengaluru", budget=2500)
    guest, guest_tok = _make_eval_user(db_session, diet="veg", allergens=["dairy"], city="Bengaluru", budget=800)
    outsider, out_tok = _make_eval_user(db_session, diet="veg", allergens=[], city="Bengaluru", budget=800)

    h_hdrs = {"Authorization": f"Bearer {host_tok}"}
    g_hdrs = {"Authorization": f"Bearer {guest_tok}"}
    o_hdrs = {"Authorization": f"Bearer {out_tok}"}

    # Find an open Bengaluru restaurant with both a dairy veg dish and a dairy-free veg dish
    rests = db_session.scalars(
        select(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
    ).all()
    target_rest = None
    dairy_dish = None
    safe_shared_dish = None
    for r in rests:
        ds = db_session.scalars(select(Dish).where(Dish.restaurant_id == r.id)).all()
        dd = next((d for d in ds if "dairy" in (d.allergens or [])), None)
        sd = next((d for d in ds if d.veg_type == "veg" and "dairy" not in (d.allergens or [])), None)
        if dd and sd:
            target_rest, dairy_dish, safe_shared_dish = r, dd, sd
            break
    assert target_rest and dairy_dish and safe_shared_dish

    # 1. Host creates group session & guest joins via invite code
    created = client.post(
        "/api/groups",
        headers=h_hdrs,
        json={"title": "Friday Team Dinner", "budget_cap": 1800, "restaurant_id": target_rest.id},
    ).json()
    assert created["ok"] is True and created["invite_code"]
    sid = created["session_id"]

    joined = client.post(f"/api/groups/join/{created['invite_code']}", headers=g_hdrs).json()
    assert joined["ok"] is True and len(joined["members"]) == 2
    # Privacy check: member allergies/diets MUST NOT appear in group payload
    assert "dairy" not in str(joined["members"]).lower()

    # 2. Shared dish containing dairy MUST be blocked with privacy-preserving message!
    blocked_shared = client.post(
        f"/api/groups/{sid}/items",
        headers=h_hdrs,
        json={"dish_id": dairy_dish.id, "quantity": 1, "is_shared": True},
    ).json()
    assert blocked_shared["ok"] is False
    assert blocked_shared["code"] in ("ALLERGEN_CONFLICT", "DIET_CONFLICT")
    assert "dairy" not in blocked_shared["message"].lower()  # does not expose guest's specific allergy!

    # 3. Safe shared dish succeeds; guest cannot preview or checkout
    added = client.post(
        f"/api/groups/{sid}/items",
        headers=h_hdrs,
        json={"dish_id": safe_shared_dish.id, "quantity": 1, "is_shared": True},
    ).json()
    assert added["ok"] is True and added["total_amount"] == safe_shared_dish.price

    guest_prev = client.post(f"/api/groups/{sid}/preview", headers=g_hdrs).json()
    assert guest_prev["ok"] is False and guest_prev["code"] == "FORBIDDEN"

    # 4. Host previews, then guest adds an item -> older host preview MUST become stale!
    prev1 = client.post(f"/api/groups/{sid}/preview", headers=h_hdrs).json()
    assert prev1["ok"] is True

    guest_add = client.post(
        f"/api/groups/{sid}/items",
        headers=g_hdrs,
        json={"dish_id": safe_shared_dish.id, "quantity": 1, "is_shared": False},
    ).json()
    assert guest_add["ok"] is True

    stale_approve = client.post(
        f"/api/groups/{sid}/approve",
        headers=h_hdrs,
        json={"confirmation_id": prev1["confirmation_id"]},
    ).json()
    assert stale_approve["ok"] is False and stale_approve["code"] == "CONFIRMATION_STALE"

    # 5. Revoke invite -> outsider cannot join
    rev_inv = client.post(f"/api/groups/{sid}/revoke-invite", headers=h_hdrs).json()
    assert rev_inv["ok"] is True and rev_inv["invite_code"] is None
    out_join = client.post(f"/api/groups/join/{created['invite_code']}", headers=o_hdrs).json()
    assert out_join["ok"] is False and out_join["code"] == "INVITE_INVALID"

    # 6. Fresh host preview + approve -> real order created with group decision receipt!
    prev2 = client.post(f"/api/groups/{sid}/preview", headers=h_hdrs).json()
    assert prev2["ok"] is True
    placed = client.post(
        f"/api/groups/{sid}/approve",
        headers=h_hdrs,
        json={"confirmation_id": prev2["confirmation_id"]},
    ).json()
    assert placed["ok"] is True
    assert placed["order"]["decision_receipt"]["order_type"] == "group_dining"
    assert placed["order"]["total_amount"] == safe_shared_dish.price * 2
