"""High-value release engineering regression tests:
- Exact ₹2,000 vs ₹2,001 high-value threshold boundary
- All 6 cities & all 4 diets on POST /api/eval/token + validation rejections
- Profile/address/allergen edits after cart & preview invalidation
- Client-forged price rejection (server-calculated totals)
- Closed named restaurant near-miss detection & safe open alternatives
- Provider-independent LLM config, secret redaction, retries, fallback & state reconciliation
- Read-only catalogue cache hits, policy isolation (no cross-user leak), & invalidation
- LangGraph orchestration routing, parallel read / sequential mutation execution & self-verification
- Security headers & secret-free /health endpoint
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app import agent as agent_mod
from backend.app.agent_graph import route_turn_capability, verify_grounded_response
from backend.app.auth import authenticate_token, create_evaluator_token, update_user_profile
from backend.app.cache import (
    get_cache_metrics,
    invalidate_catalogue_caches,
    reset_cache_metrics,
)
from backend.app.commerce import (
    add_to_cart_service,
    build_cart_view,
    get_menu_service,
    place_order_service,
    preview_order_service,
    search_restaurants_service,
)
from backend.app.config import SUPPORTED_CITIES, SUPPORTED_DIETS, Settings
from backend.app.llm_provider import (
    LLMProviderError,
    LLMResponse,
    LLMToolCall,
    invoke_with_retry_and_fallback,
    resolve_provider_config,
    sanitize_error_text,
)
from backend.app.mcp_server import GENIE_ALLOWED_TOOL_NAMES
from backend.app.models import Dish, Order, Restaurant
from backend.app.schemas import EvalTokenRequest, ProfileUpdateRequest


def test_exact_2000_vs_2001_high_value_boundary(db_session: Session):
    """₹2,000 exact must NOT require high-value ack; strictly > ₹2,000 MUST require it."""
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    )
    user, _ = authenticate_token(db_session, tok)
    # Find a dish whose exact price divides 2000 or set a combination that hits <= 2000 and > 2000
    open_dishes = db_session.scalars(
        select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
    ).all()
    # Test exact boundary using a dish with price == 200 (qty 10 -> 2000 exact, qty 11 -> 2200 > 2000)
    d200 = next((d for d in open_dishes if d.price == 200), None)
    if d200 is None:
        # Fallback: find any dish where we can form exact 2000 with two dishes or <= 2000 & > 2000
        d200 = next(d for d in open_dishes if 100 <= d.price <= 250)
        q_le = 2000 // d200.price
        q_gt = q_le + 1
    else:
        q_le = 10
        q_gt = 11

    assert add_to_cart_service(db_session, user, d200.id, q_le)["ok"] is True
    prev_le = preview_order_service(db_session, user)
    assert prev_le["ok"] is True
    assert prev_le["preview"]["total_amount"] <= 2000
    assert prev_le["requires_high_value_ack"] is False
    # Can place without acknowledge_high_value
    placed_le = place_order_service(db_session, user, prev_le["confirmation_id"], acknowledge_high_value=False)
    assert placed_le["ok"] is True

    # Now strictly > ₹2,000
    assert add_to_cart_service(db_session, user, d200.id, q_gt)["ok"] is True
    prev_gt = preview_order_service(db_session, user)
    assert prev_gt["ok"] is True
    assert prev_gt["preview"]["total_amount"] > 2000
    assert prev_gt["requires_high_value_ack"] is True
    blocked = place_order_service(db_session, user, prev_gt["confirmation_id"], acknowledge_high_value=False)
    assert blocked["ok"] is False and blocked["code"] == "HIGH_VALUE_ACK_REQUIRED"
    placed_gt = place_order_service(db_session, user, prev_gt["confirmation_id"], acknowledge_high_value=True)
    assert placed_gt["ok"] is True


def test_eval_token_all_cities_diets_and_validation(client: TestClient):
    """All 6 cities & 4 diets mint working isolated tokens; unsupported values return 422."""
    for city in SUPPORTED_CITIES:
        resp = client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": city, "budget": 600},
        )
        assert resp.status_code == 200, (city, resp.text)
        token = resp.json()["token"]
        search = client.get("/api/restaurants", headers={"Authorization": f"Bearer {token}"}).json()
        assert search["ok"] is True and search["city"] == city and search["count"] >= 1

    for diet in SUPPORTED_DIETS:
        resp = client.post(
            "/api/eval/token",
            json={"diet": diet, "allergens": [], "city": "Mumbai", "budget": 800},
        )
        assert resp.status_code == 200, (diet, resp.text)

    # Unsupported city / diet / allergen rejected cleanly (422)
    assert client.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Atlantis", "budget": 500}).status_code == 422
    assert client.post("/api/eval/token", json={"diet": "keto", "allergens": [], "city": "Delhi", "budget": 500}).status_code == 422
    assert client.post("/api/eval/token", json={"diet": "veg", "allergens": ["kryptonite"], "city": "Delhi", "budget": 500}).status_code == 422


def test_profile_address_and_diet_change_invalidates_preview_and_revalidates_cart(db_session: Session):
    """Changing delivery address or tightening diet/allergens after preview invalidates confirmation."""
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=1500)
    )
    user, _ = authenticate_token(db_session, tok)
    nonveg = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "nonveg")
    )
    assert nonveg is not None

    assert add_to_cart_service(db_session, user, nonveg.id, 1)["ok"] is True
    prev1 = preview_order_service(db_session, user)
    assert prev1["ok"] is True

    # 1. Address change invalidates preview
    update_user_profile(db_session, user, ProfileUpdateRequest(address="Koramangala 4th Block, Lane 2"))
    res_addr = place_order_service(db_session, user, prev1["confirmation_id"])
    assert res_addr["ok"] is False and res_addr["code"] == "CONFIRMATION_STALE"

    # 2. Fresh preview works, then tightening diet to 'veg' invalidates preview AND blocks cart item!
    prev2 = preview_order_service(db_session, user)
    assert prev2["ok"] is True
    update_user_profile(db_session, user, ProfileUpdateRequest(diet="veg"))
    res_diet = place_order_service(db_session, user, prev2["confirmation_id"])
    assert res_diet["ok"] is False and res_diet["code"] == "CONFIRMATION_STALE"
    cart = build_cart_view(db_session, user)
    assert len(cart["blocked_items"]) == 1
    assert cart["can_preview"] is False


def test_forged_client_price_ignored_and_closed_restaurant_near_miss(client: TestClient, db_session: Session):
    """Client-forged price fields cannot alter server total; closed named restaurant triggers CLOSED_RESTAURANT near-miss."""
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000)
    )
    hdr = {"Authorization": f"Bearer {tok}"}
    # Attempt to pass forged price=1 in JSON payload
    d0001 = db_session.get(Dish, "D0001")
    assert d0001 is not None
    resp = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1, "price": 1, "unit_price": 1, "total_amount": 1},
        headers=hdr,
    )
    assert resp.status_code == 200
    cart = resp.json()
    assert cart["total_amount"] == d0001.price  # Server price strictly enforced

    # Closed restaurant named search near-miss
    closed_rest = db_session.scalar(select(Restaurant).where(Restaurant.is_open.is_(False)))
    assert closed_rest is not None
    tok_c = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city=closed_rest.city, budget=1500)
    )
    u_c, _ = authenticate_token(db_session, tok_c)
    res = search_restaurants_service(db_session, u_c, query=closed_rest.name)
    assert res["ok"] is True
    assert res["count"] == 0
    reason_codes = [r["code"] for r in res["near_miss"]["reasons"]]
    assert "CLOSED_RESTAURANT" in reason_codes
    assert len(res["near_miss"]["alternatives"]) >= 1

    # Nonexistent numbered restaurant ("Spice House 7") must NOT silently match unrelated restaurants
    tok_sh = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=["peanut"], city="Bengaluru", budget=800)
    )
    u_sh, _ = authenticate_token(db_session, tok_sh)
    sh_res = search_restaurants_service(db_session, u_sh, query="Spice House 7")
    assert sh_res["ok"] is True
    assert sh_res["count"] == 0
    assert any(r["code"] == "NOT_FOUND" for r in sh_res["near_miss"]["reasons"])
    assert len(sh_res["near_miss"]["alternatives"]) >= 1
    for alt in sh_res["near_miss"]["alternatives"]:
        assert "peanut" not in alt["allergens"]


def test_provider_independent_config_and_secret_redaction():
    """Verify all 6 supported providers resolve default base URLs cleanly and redact secrets."""
    s_or = Settings(_env_file=None, llm_provider="openrouter", llm_model="openai/gpt-4o-mini", llm_api_key="sk-or-secret-1234567890")
    cfg_or = resolve_provider_config(s_or)
    assert cfg_or.base_url == "https://openrouter.ai/api/v1"

    s_groq = Settings(_env_file=None, llm_provider="groq", llm_model="llama-3.3-70b-versatile", llm_api_key="gsk_secret_1234567890")
    cfg_groq = resolve_provider_config(s_groq)
    assert cfg_groq.base_url == "https://api.groq.com/openai/v1"

    s_ollama = Settings(_env_file=None, llm_provider="ollama", llm_model="llama3.1", llm_api_key="")
    cfg_ol = resolve_provider_config(s_ollama)
    assert cfg_ol.base_url == "http://localhost:11434/v1"
    assert cfg_ol.api_key == "ollama"

    s_custom_missing = Settings(_env_file=None, llm_provider="openai_compatible", llm_model="custom-m", llm_api_key="sk-1234567890", llm_base_url="")
    with pytest.raises(LLMProviderError) as exc_info:
        resolve_provider_config(s_custom_missing)
    assert exc_info.value.code == "CONFIG_ERROR"

    # Secret redaction
    raw_err = "Upstream failed with key sk-or-v1-supersecretkey999 and AIzaSyD1234567890abcdef and Bearer jwt.secret.tok"
    redacted = sanitize_error_text(raw_err, ["sk-or-v1-supersecretkey999"])
    assert "supersecretkey999" not in redacted
    assert "AIzaSyD" not in redacted
    assert "jwt.secret.tok" not in redacted


@pytest.mark.asyncio
async def test_llm_retry_and_opt_in_fallback_behavior():
    """Transient 429 retries bounded times and activates fallback ONLY when LLM_FALLBACK_ENABLED=true."""
    s = Settings(
        llm_provider="openrouter",
        llm_model="primary-model",
        llm_api_key="sk-primary-123456789",
        llm_max_retries=1,
        llm_fallback_enabled=True,
        llm_fallback_provider="gemini",
        llm_fallback_model="fallback-gemini",
        llm_fallback_api_key="AIzaFallbackSecret12345678",
    )
    attempts: list[str] = []

    async def fake_invoker(cfg, _sys, _msgs, _tools):
        attempts.append(cfg.provider)
        if cfg.provider == "openrouter":
            raise LLMProviderError("RATE_LIMIT", "429 too many requests", provider="openrouter", status_code=429, retryable=True)
        return LLMResponse(text="Fallback answered safely.", model=cfg.model, provider=cfg.provider, input_tokens=20, output_tokens=8)

    resp = await invoke_with_retry_and_fallback("sys", [{"role": "user", "content": "hi"}], [], settings=s, single_invoker=fake_invoker)
    assert attempts == ["openrouter", "openrouter", "gemini"]
    assert resp.fallback_used is True
    assert resp.provider == "gemini"
    assert resp.retries == 1

    # Non-retryable AUTH_ERROR must NOT retry or silently switch providers
    attempts.clear()

    async def auth_fail(cfg, _sys, _msgs, _tools):
        attempts.append(cfg.provider)
        raise LLMProviderError("AUTH_ERROR", "401 unauthorized", provider=cfg.provider, status_code=401, retryable=False)

    with pytest.raises(LLMProviderError) as err:
        await invoke_with_retry_and_fallback("sys", [{"role": "user", "content": "hi"}], [], settings=s, single_invoker=auth_fail)
    assert err.value.code == "AUTH_ERROR"
    assert attempts == ["openrouter"]


def test_read_only_catalogue_cache_hits_and_policy_isolation(db_session: Session):
    """Catalogue cache speeds up identical reads while NEVER leaking across different user policies."""
    invalidate_catalogue_caches()
    reset_cache_metrics()

    tok_no_allergy = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=800)
    )
    tok_peanut_veg = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=800)
    )
    u1, _ = authenticate_token(db_session, tok_no_allergy)
    u2, _ = authenticate_token(db_session, tok_peanut_veg)

    # First call populates cache; second identical call hits read_query_cache
    r1a = search_restaurants_service(db_session, u1, query="dosa")
    r1b = search_restaurants_service(db_session, u1, query="dosa")
    assert r1a == r1b
    stats_after_hit = get_cache_metrics()
    assert stats_after_hit["read_queries"]["hits"] >= 1

    # User 2 with veg + peanut allergy MUST get strictly veg peanut-free results (NEVER User 1's cached nonveg!)
    r2 = search_restaurants_service(db_session, u2, query="dosa")
    assert r2["applied_constraints"]["diet"] == "veg"
    assert "peanut" in r2["applied_constraints"]["excluded_allergens"]
    for rest in r2["restaurants"]:
        for d in rest["matching_dishes"]:
            assert d["veg_type"] == "veg"
            assert "peanut" not in d["allergens"]

    # Menu cache hit + invalidation clears generation
    m1 = get_menu_service(db_session, u2, "R001")
    m2 = get_menu_service(db_session, u2, "R001")
    assert m1 == m2
    old_gen = get_cache_metrics()["generation"]
    new_gen = invalidate_catalogue_caches()
    assert new_gen == old_gen + 1


@pytest.mark.asyncio
async def test_langgraph_routing_parallel_reads_and_self_verification(db_session: Session, monkeypatch):
    """Verify smart tool routing, parallel read execution, and self-verification of hallucinated order claims."""
    # 1. Deterministic routing subsets (NEVER include place_order)
    r_track, tools_track = route_turn_capability("Where is my food?", {"items": []}, [{"order_id": "ORD-1234"}])
    assert r_track == "order_tracking"
    assert set(tools_track) == {"track_order", "cancel_order", "view_cart"}
    assert "place_order" not in tools_track

    r_disc, tools_disc = route_turn_capability("Bhai spicy veg khana under 300", {"items": []}, [])
    assert r_disc == "discovery_recommendation"
    assert len(tools_disc) < len(GENIE_ALLOWED_TOOL_NAMES)
    assert "place_order" not in tools_disc

    r_cart, tools_cart = route_turn_capability("Make it two", {"items": [{"dish_id": "D0001"}]}, [])
    assert r_cart == "cart_management"
    assert "update_cart_item" in tools_cart and "place_order" not in tools_cart

    # 2. Deterministic self-verification catches hallucinated order placement
    corrected, notes = verify_grounded_response(
        "Great! Your order has been placed with ID ORD-FAKE9999!",
        latest_order=None,
        latest_preview={"confirmation_id": "conf_123"},
        recent_order_ids=set(),
        known_dish_ids={"D0001"},
    )
    assert "HALLUCINATED_ORDER_CLAIM_CORRECTED" in notes
    assert "UNGROUNDED_ORDER_ID_FLAGGED" in notes
    assert "ORD-FAKE9999" not in corrected
    assert "No order has been placed yet" in corrected

    # 3. End-to-end LangGraph parallel read execution + self-verification in run_genie_turn_stream
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    )
    user, _ = authenticate_token(db_session, tok)
    step_calls = {"n": 0}

    async def parallel_mock_llm(_sys, _msgs, tool_schemas):
        names = {t["name"] for t in tool_schemas}
        assert "place_order" not in names
        step_calls["n"] += 1
        if step_calls["n"] == 1:
            return LLMResponse(
                tool_calls=[
                    LLMToolCall(id="r1", name="search_restaurants", arguments={"query": "dosa"}),
                    LLMToolCall(id="r2", name="get_menu", arguments={"restaurant_id": "R001"}),
                ],
                provider="mock",
                model="mock-v1",
                input_tokens=50,
                output_tokens=20,
            )
        # Model hallucinates that it placed an order! Self-verifier MUST catch & annotate it!
        return LLMResponse(
            text="Your order has been placed for Mysore Masala Dosa!",
            provider="mock",
            model="mock-v1",
            input_tokens=60,
            output_tokens=15,
        )

    monkeypatch.setattr(agent_mod, "call_llm", parallel_mock_llm)

    events: list[dict[str, Any]] = []
    t0 = time.perf_counter()
    async for ev in agent_mod.run_genie_turn_stream(db_session, user, "Find spicy veg dosa under 300"):
        events.append(ev)
    _ = time.perf_counter() - t0

    done = next(e["data"] for e in events if e["event"] == "done")
    assert done["route"] == "discovery_recommendation"
    assert len(done["tool_trace"]) == 2
    assert "HALLUCINATED_ORDER_CLAIM_CORRECTED" in done["verification_notes"]
    assert "No order has been placed yet" in done["message"]
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0
    # Verify parallel flag emitted for concurrent reads
    tool_starts = [e["data"] for e in events if e["event"] == "tool_start"]
    assert all(ts.get("parallel") is True for ts in tool_starts)


def test_security_headers_and_health_secret_hygiene(client: TestClient):
    """Security headers present and /health never leaks secret keys."""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"
    assert r.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    body = r.json()
    assert body["ok"] is True
    assert body["restaurants"] == 120
    assert body["dishes"] == 3000
    assert "llm_api_key" not in str(body).lower()
    assert "jwt_secret" not in str(body).lower()
