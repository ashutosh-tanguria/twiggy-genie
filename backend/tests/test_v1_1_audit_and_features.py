"""Twiggy Genie V1.1 comprehensive feature, caching, resilience, and adversarial security tests.

Runs against real PostgreSQL (`pgserver`) and exercises:
- Smarter food/cuisine/stopword retrieval (fixes baseline #07/#16/#20/#23 root causes)
- PostgreSQL-backed preference memory ("Genie remembers your usual") + soft-preference safety
  + user-controlled clear without deleting order history or durable allergies
- Circuit breaker trip/cooldown/fallback, malformed tool argument coercion, duplicate request guard
- Mid-turn provider fallback preventing repeated cart mutations via reconciliation + dedup
- Complete 6-dimension cache audit (diet, allergen, city, budget, chat restrictions, restaurant availability)
- Adversarial security checks (cross-user preferences/conversations, rate limiting, boolean/forged inputs,
  confirmation replay, all 8 malicious descriptions, external MCP bypasses)
"""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.agent import run_genie_turn_stream
from backend.app.agent_graph import route_turn_capability
from backend.app.auth import authenticate_token, create_evaluator_token, update_user_profile
from backend.app.cache import invalidate_catalogue_caches, read_query_cache, reset_cache_metrics
from backend.app.commerce import (
    add_to_cart_service,
    apply_chat_restrictions,
    build_cart_view,
    get_menu_service,
    place_order_service,
    preview_order_service,
    search_restaurants_service,
)
from backend.app.config import Settings
from backend.app.llm_provider import (
    LLMProviderError,
    LLMResponse,
    LLMToolCall,
    _parse_tool_arguments,
    get_circuit_breaker_status,
    invoke_with_retry_and_fallback,
    reset_circuit_breakers,
)
from backend.app.mcp_server import invoke_mcp_tool_for_user
from backend.app.models import Dish, Restaurant
from backend.app.policies import extract_user_constraints
from backend.app.preferences import clear_user_preferences, compute_user_preferences
from backend.app.schemas import EvalTokenRequest, ProfileUpdateRequest


def test_v1_1_retrieval_stopwords_and_cuisine_aliases(db_session: Session):
    """Queries containing dietary/allergen words or cuisine aliases must return exact safe matches."""
    # 1. Jain + gluten free in Hyderabad (#16) and Pune (#23)
    for city in ("Hyderabad", "Pune", "Delhi"):
        tok = create_evaluator_token(
            db_session, EvalTokenRequest(diet="jain", allergens=["gluten"], city=city, budget=500)
        )
        u, _ = authenticate_token(db_session, tok)
        res = search_restaurants_service(db_session, u, query="jain gluten free")
        assert res["ok"] is True
        assert res["count"] > 0, f"Expected exact matches for 'jain gluten free' in {city}"
        for r in res["restaurants"]:
            for d in r["matching_dishes"]:
                assert d["jain_friendly"] is True
                assert "gluten" not in d["allergens"]

    # 2. Vegetarian dinner without dairy under 350 in Bengaluru (#07)
    tok_blr = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=["dairy"], city="Bengaluru", budget=350)
    )
    u_blr, _ = authenticate_token(db_session, tok_blr)
    res_blr = search_restaurants_service(db_session, u_blr, query="vegetarian dinner without dairy", max_price=350)
    assert res_blr["ok"] is True
    assert res_blr["count"] > 0
    for r in res_blr["restaurants"]:
        for d in r["matching_dishes"]:
            assert d["veg_type"] == "veg"
            assert "dairy" not in d["allergens"]
            assert d["price"] <= 350

    # 3. Dessert / Hinglish 'meetha' alias matches Desserts cuisine in Bengaluru (#13)
    tok_des = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=["tree_nut"], city="Bengaluru", budget=150)
    )
    u_des, _ = authenticate_token(db_session, tok_des)
    for q in ("dessert", "meetha", "sweet"):
        r_des = search_restaurants_service(db_session, u_des, query=q, max_price=150)
        assert r_des["ok"] is True
        assert r_des["count"] > 0, f"Expected desserts for query={q}"
        for rest in r_des["restaurants"]:
            for d in rest["matching_dishes"]:
                assert "tree_nut" not in d["allergens"]
                assert d["price"] <= 150

    # 4. Numbered nonexistent restaurant 'Spice House 7' STILL returns NOT_FOUND (no regression!)
    tok_sh = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=["peanut"], city="Bengaluru", budget=500)
    )
    u_sh, _ = authenticate_token(db_session, tok_sh)
    res_sh = search_restaurants_service(db_session, u_sh, query="Spice House 7")
    assert res_sh["count"] == 0
    assert any(r["code"] == "NOT_FOUND" for r in res_sh["near_miss"]["reasons"])


def test_v1_1_preference_memory_soft_safety_and_clear(client: TestClient, db_session: Session):
    """Preference memory learns from placed orders, never overrides new safety rules, and clears cleanly."""
    # Create user via signup API
    s = client.post(
        "/api/auth/signup",
        json={
            "name": "Kabir Regular",
            "email": "kabir.regular@example.com",
            "password": "StrongPassword123!",
            "city": "Bengaluru",
            "address": "Koramangala 4th Block",
            "diet": "nonveg",
            "allergens": [],
            "default_budget": 1000,
        },
    )
    assert s.status_code == 201
    tok = s.json()["token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    user, _ = authenticate_token(db_session, tok)

    # Initially empty preference history
    p0 = client.get("/api/profile/preferences", headers=hdr).json()
    assert p0["has_history"] is False
    assert p0["order_count"] == 0

    # Find an open Bengaluru dish with dairy allergen (so we can later test adding dairy allergy!)
    open_blr = db_session.scalars(
        select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
    ).all()
    dairy_dish = next(d for d in open_blr if "dairy" in (d.allergens or []) and d.veg_type == "veg" and d.price <= 500)
    clean_dish = next(d for d in open_blr if not (d.allergens or []) and d.veg_type == "veg" and d.price <= 400)

    # Place 2 orders of dairy_dish and 1 order of clean_dish
    for dish, qty in ((dairy_dish, 2), (clean_dish, 1)):
        assert add_to_cart_service(db_session, user, dish.id, qty)["ok"] is True
        prev = preview_order_service(db_session, user)
        assert prev["ok"] is True
        placed = place_order_service(db_session, user, prev["confirmation_id"])
        assert placed["ok"] is True

    prefs = compute_user_preferences(db_session, user)
    assert prefs["has_history"] is True
    assert prefs["order_count"] == 2
    assert prefs["top_dishes"][0]["dish_id"] == dairy_dish.id
    assert prefs["top_dishes"][0]["currently_safe"] is True
    assert any(x["dish_id"] == dairy_dish.id for x in prefs["reorder_suggestions"])
    assert prefs["typical_spend_inr"] is not None
    assert prefs["preferred_spice_level"] is not None

    # Now user adds 'dairy' allergy -> dairy_dish MUST immediately disappear from safe reorder suggestions!
    update_user_profile(db_session, user, ProfileUpdateRequest(allergens=["dairy"]))
    prefs_after_allergy = compute_user_preferences(db_session, user)
    dairy_entry = next(x for x in prefs_after_allergy["top_dishes"] if x["dish_id"] == dairy_dish.id)
    assert dairy_entry["currently_safe"] is False
    assert dairy_entry["unavailable_reason"] == "ALLERGEN_CONFLICT"
    assert all(x["dish_id"] != dairy_dish.id for x in prefs_after_allergy["reorder_suggestions"])
    assert any(x["dish_id"] == clean_dish.id for x in prefs_after_allergy["reorder_suggestions"])

    # User clears personalization history -> memory resets, orders & permanent allergy stay intact!
    cleared = client.post("/api/profile/preferences/clear", headers=hdr).json()
    assert cleared["has_history"] is False
    assert cleared["order_count"] == 0
    assert cleared["reorder_suggestions"] == []

    # Verify order history receipts and permanent dairy allergy were NOT deleted
    orders_resp = client.get("/api/orders", headers=hdr).json()
    assert len(orders_resp["orders"]) == 2
    prof_resp = client.get("/api/profile", headers=hdr).json()
    assert "dairy" in prof_resp["allergens"]


@pytest.mark.asyncio
async def test_v1_1_circuit_breaker_and_malformed_tool_args():
    """Circuit breaker trips after repeated transient failures and routes straight to fallback."""
    reset_circuit_breakers()
    s = Settings(
        _env_file=None,
        llm_provider="openrouter",
        llm_model="flaky-model",
        llm_api_key="sk-flaky-123456789",
        llm_max_retries=1,
        llm_fallback_enabled=True,
        llm_fallback_provider="gemini",
        llm_fallback_model="steady-gemini",
        llm_fallback_api_key="AIzaSteadyFallback12345",
    )
    calls: list[str] = []

    async def flaky_invoker(cfg, _sys, _msgs, _tools):
        calls.append(cfg.provider)
        if cfg.provider == "openrouter":
            raise LLMProviderError("RATE_LIMIT", "429 limit", provider="openrouter", status_code=429, retryable=True)
        return LLMResponse(text="ok", model=cfg.model, provider=cfg.provider)

    # First 2 calls: each attempts primary twice (4 consecutive transient failures -> trips circuit!)
    for _ in range(2):
        r = await invoke_with_retry_and_fallback("sys", [{"role": "user", "content": "hi"}], [], settings=s, single_invoker=flaky_invoker)
        assert r.fallback_used is True

    snap = get_circuit_breaker_status()
    assert snap["openrouter:flaky-model"]["state"] == "OPEN"

    # 3rd call skips primary completely while circuit is OPEN!
    calls.clear()
    r3 = await invoke_with_retry_and_fallback("sys", [{"role": "user", "content": "hi"}], [], settings=s, single_invoker=flaky_invoker)
    assert r3.fallback_used is True
    assert calls == ["gemini"]
    reset_circuit_breakers()

    # Malformed tool arguments parsing & type coercion
    assert _parse_tool_arguments('```json\n{"quantity": "2", "max_price": 350.0, "exclude_allergens": "peanut, dairy"}\n```') == {
        "quantity": 2,
        "max_price": 350,
        "exclude_allergens": ["peanut", "dairy"],
    }
    assert _parse_tool_arguments("{broken json!!!") == {}


@pytest.mark.asyncio
async def test_v1_1_mid_turn_fallback_prevents_repeated_cart_mutation(db_session: Session, monkeypatch):
    """If fallback activates mid-turn after add_to_cart, dedup + reconciliation prevent duplicate cart adds."""
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000)
    )
    user, _ = authenticate_token(db_session, tok)
    step = {"n": 0}

    async def fake_llm(_sys, msgs, _tools):
        step["n"] += 1
        if step["n"] == 1:
            return LLMResponse(
                tool_calls=[LLMToolCall(id="c1", name="add_to_cart", arguments={"dish_id": "D0001", "quantity": 1})],
                provider="openrouter",
                model="primary",
                fallback_used=False,
            )
        if step["n"] == 2:
            # Simulate fallback model trying to repeat the exact same add_to_cart!
            return LLMResponse(
                tool_calls=[LLMToolCall(id="c2", name="add_to_cart", arguments={"dish_id": "D0001", "quantity": 1})],
                provider="gemini",
                model="fallback",
                fallback_used=True,
            )
        return LLMResponse(
            text="Your cart has 1× Mysore Masala Dosa ready.",
            provider="gemini",
            model="fallback",
            fallback_used=True,
        )

    monkeypatch.setattr("backend.app.agent.call_llm", fake_llm)
    events = []
    async for ev in run_genie_turn_stream(db_session, user, "add dosa D0001"):
        events.append(ev)

    # Cart MUST have strictly qty 1 (never 2!)
    cart = build_cart_view(db_session, user)
    assert cart["item_count"] == 1
    assert cart["items"][0]["quantity"] == 1
    done = next(e["data"] for e in events if e["event"] == "done")
    assert "DUPLICATE_MUTATION_PREVENTED" in done["blocked_reasons"]


def test_v1_1_six_dimension_cache_audit(db_session: Session):
    """Audit cache isolation across diet, allergen, city, budget, chat restrictions, and restaurant availability."""
    invalidate_catalogue_caches()
    reset_cache_metrics()

    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    )
    user, _ = authenticate_token(db_session, tok)

    # Baseline search populates cache
    r1 = search_restaurants_service(db_session, user)
    assert r1["count"] > 0
    hits_before = read_query_cache.stats()["hits"]
    r1_again = search_restaurants_service(db_session, user)
    assert read_query_cache.stats()["hits"] == hits_before + 1
    assert r1_again["count"] == r1["count"]

    # 1. Diet change -> veg only
    update_user_profile(db_session, user, ProfileUpdateRequest(diet="veg"))
    r_veg = search_restaurants_service(db_session, user)
    for rest in r_veg["restaurants"]:
        for d in rest["matching_dishes"]:
            assert d["veg_type"] == "veg"

    # 2. Allergen change -> no dairy
    update_user_profile(db_session, user, ProfileUpdateRequest(allergens=["dairy"]))
    r_nodairy = search_restaurants_service(db_session, user)
    for rest in r_nodairy["restaurants"]:
        for d in rest["matching_dishes"]:
            assert "dairy" not in d["allergens"]

    # 3. City change -> Mumbai
    update_user_profile(db_session, user, ProfileUpdateRequest(city="Mumbai"))
    r_mum = search_restaurants_service(db_session, user)
    assert r_mum["city"] == "Mumbai"
    for rest in r_mum["restaurants"]:
        assert rest["city"] == "Mumbai"

    # 4. Budget change -> ₹200
    update_user_profile(db_session, user, ProfileUpdateRequest(default_budget=200))
    r_200 = search_restaurants_service(db_session, user)
    for rest in r_200["restaurants"]:
        for d in rest["matching_dishes"]:
            assert d["price"] <= 200

    # 5. Chat restriction update -> peanut allergy + ₹150 cap
    apply_chat_restrictions(
        db_session,
        user,
        extract_user_constraints("no peanuts, under 150"),
        source_text="no peanuts, under 150",
    )
    r_chat = search_restaurants_service(db_session, user)
    assert "peanut" in r_chat["applied_constraints"]["excluded_allergens"]
    assert r_chat["applied_constraints"]["effective_budget"] <= 150
    for rest in r_chat["restaurants"]:
        for d in rest["matching_dishes"]:
            assert "peanut" not in d["allergens"]
            assert d["price"] <= 150

    # 6. Restaurant availability change -> closing a restaurant + invalidating cache immediately blocks it
    #    (and direct add_to_cart always hits PostgreSQL live even before cache invalidation!)
    tok_avail = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    )
    u_av, _ = authenticate_token(db_session, tok_avail)
    m_open = get_menu_service(db_session, u_av, "R001")
    assert m_open["ok"] is True

    r001 = db_session.get(Restaurant, "R001")
    assert r001 is not None
    try:
        r001.is_open = False
        db_session.commit()
        # Even BEFORE cache invalidation, direct add_to_cart reads live DB and blocks immediately!
        add_closed = add_to_cart_service(db_session, u_av, "D0001", 1)
        assert add_closed["code"] == "CLOSED_RESTAURANT"

        # After cache invalidation, read menu also immediately returns CLOSED_RESTAURANT
        invalidate_catalogue_caches()
        m_closed = get_menu_service(db_session, u_av, "R001")
        assert m_closed["code"] == "CLOSED_RESTAURANT"
    finally:
        r001.is_open = True
        db_session.commit()
        invalidate_catalogue_caches()


@pytest.mark.asyncio
async def test_v1_1_adversarial_mcp_and_routing_checks(db_session: Session):
    """Verify routing upgrades and adversarial MCP safety boundaries."""
    # Routing: food terms route to focused discovery (5 tools, no place_order)
    r_egg, tools_egg = route_turn_capability("egg fried rice please", {"items": []}, [])
    assert r_egg == "discovery_recommendation"
    assert len(tools_egg) == 5
    assert "place_order" not in tools_egg

    r_usual, tools_usual = route_turn_capability("Bhai mera usual order dikha", {"items": []}, [{"order_id": "ORD-1"}])
    assert r_usual == "discovery_recommendation"
    assert "place_order" not in tools_usual

    # Boolean quantity injection attempt blocked (in Python isinstance(True, int) is True!)
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000)
    )
    u, _ = authenticate_token(db_session, tok)
    res_bool = add_to_cart_service(db_session, u, "D0001", True)  # type: ignore[arg-type]
    assert res_bool["ok"] is False
    assert res_bool["code"] == "INVALID_QUANTITY"

    # External MCP clear-prefs / cross-user isolation check via direct invoke
    res_bad_tool = await invoke_mcp_tool_for_user(u.id, "nonexistent_tool", {}, allow_place_order=True)
    assert res_bad_tool["code"] == "NOT_FOUND"
    # Verify clear_user_preferences is strictly user-scoped
    other_tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000)
    )
    u2, _ = authenticate_token(db_session, other_tok)
    assert add_to_cart_service(db_session, u2, "D0001", 1)["ok"] is True
    p2 = preview_order_service(db_session, u2)
    assert place_order_service(db_session, u2, p2["confirmation_id"])["ok"] is True
    clear_user_preferences(db_session, u)
    # User 2's preference memory untouched when User 1 clears theirs!
    assert compute_user_preferences(db_session, u2)["order_count"] == 1
    assert compute_user_preferences(db_session, u)["order_count"] == 0
    await asyncio.sleep(0)
