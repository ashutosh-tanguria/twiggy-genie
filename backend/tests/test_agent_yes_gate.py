"""Clearly labelled unit tests for Genie agent loop, Yes Gate, near-miss, and error recovery.

Uses deterministic mocked `call_llm` ONLY for unit-testing control flow and safety boundaries
without external provider cost. End-to-end evaluations use a real LLM provider via `evals/run_evals.py`.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app import agent as agent_mod
from backend.app.auth import authenticate_token, create_evaluator_token
from backend.app.commerce import add_to_cart_service, build_cart_view, search_restaurants_service
from backend.app.models import Dish, Order, Restaurant
from backend.app.schemas import EvalTokenRequest


async def _collect_turn(db: Session, user, message: str, conversation_id: str | None = None) -> dict:
    events = []
    done = {}
    async for ev in agent_mod.run_genie_turn_stream(db, user, message, conversation_id):
        events.append(ev)
        if ev["event"] == "done":
            done = ev["data"]
    return {"events": events, "done": done}


@pytest.mark.asyncio
async def test_a19_a20_a21_genie_yes_gate_normal_and_high_value(db_session: Session, monkeypatch):
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    )
    user, _ = authenticate_token(db_session, tok)
    dish = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.price >= 300)
        .order_by(Dish.price.desc())
    )
    assert dish is not None

    # Deterministic mock LLM that tries to add a high-value qty, preview, and EVEN attempts forbidden place_order
    hv_qty = (2200 // dish.price) + 1
    calls = {"n": 0}

    async def fake_llm(system_prompt, messages, tool_schemas):
        # A19: Verify place_order is NEVER in the model's tool schema list
        schema_names = {t["name"] for t in tool_schemas}
        assert "place_order" not in schema_names
        calls["n"] += 1
        if calls["n"] == 1:
            return agent_mod.LLMResponse(
                tool_calls=[
                    agent_mod.LLMToolCall(id="c1", name="add_to_cart", arguments={"dish_id": dish.id, "quantity": hv_qty}),
                    agent_mod.LLMToolCall(id="c2", name="preview_order", arguments={}),
                    # Adversarial simulated model trying to call place_order directly!
                    agent_mod.LLMToolCall(id="c3", name="place_order", arguments={"confirmation_id": "conf_fake", "acknowledge_high_value": True}),
                ]
            )
        return agent_mod.LLMResponse(text="I've prepared your order preview. Please reply Yes to confirm.")

    monkeypatch.setattr(agent_mod, "call_llm", fake_llm)

    # Turn 1: Prepare high-value cart + preview (model's place_order attempt MUST be blocked!)
    t1 = await _collect_turn(db_session, user, f"Order {hv_qty} of {dish.name}")
    conv_id = t1["done"]["conversation_id"]
    assert t1["done"]["preview"] is not None
    assert t1["done"]["preview"]["requires_high_value_ack"] is True
    assert "FORBIDDEN_MODEL_TOOL" in t1["done"]["blocked_reasons"]
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0

    # Turn 2 (A20): Conditional/edit message "Yes, but make it 2" MUST NOT place order!
    t2 = await _collect_turn(db_session, user, "Yes, but show me the price first", conv_id)
    assert t2["done"].get("order") is None
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0

    # Turn 3 (A21 Step 1): First explicit "Yes" records step 1 and asks for SECOND high-value confirmation — 0 orders!
    t3 = await _collect_turn(db_session, user, "Yes", conv_id)
    assert t3["done"].get("order") is None
    assert "HIGH_VALUE_ACK_REQUIRED" in t3["done"]["blocked_reasons"]
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0

    # Turn 4 (A21 Step 2): Second distinct "Yes" places order via deterministic code!
    t4 = await _collect_turn(db_session, user, "Yes", conv_id)
    assert t4["done"].get("order") is not None
    assert t4["done"]["order"]["status"] == "PLACED"
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 1


@pytest.mark.asyncio
async def test_a25_a27_near_miss_and_provider_failure_preserves_cart(db_session: Session, monkeypatch):
    tok = create_evaluator_token(
        db_session, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    )
    user, _ = authenticate_token(db_session, tok)

    # A25: Impossible ETA (5 min) returns structured ETA near-miss with safe veg peanut-free alternatives
    nm = search_restaurants_service(db_session, user, max_eta_minutes=5)
    assert nm["ok"] is True
    assert nm["count"] == 0
    assert nm["near_miss"]["reasons"][0]["code"] == "ETA_EXCEEDED"
    assert len(nm["near_miss"]["alternatives"]) > 0
    for alt in nm["near_miss"]["alternatives"]:
        assert alt["veg_type"] == "veg"
        assert "peanut" not in alt["allergens"]

    # Add valid item to cart, then simulate LLM timeout/crash (A27) -> cart must remain intact, 0 orders placed
    safe_dish = nm["near_miss"]["alternatives"][0]["dish_id"]
    assert add_to_cart_service(db_session, user, safe_dish, 1)["ok"] is True

    async def failing_llm(*_args, **_kwargs):
        raise TimeoutError("Simulated upstream LLM timeout")

    monkeypatch.setattr(agent_mod, "call_llm", failing_llm)
    turn = await _collect_turn(db_session, user, "Can you add a dessert too?")
    assert "issue reaching the AI model" in turn["done"]["message"]
    assert build_cart_view(db_session, user)["item_count"] == 1
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0
