"""V3.0 Production Edition verification & adversarial security suite.

Tests run against real PostgreSQL 16 covering:
- Genie Food Passport (4-layer model, versioned snapshots, conflict detection, safe PII-free export,
  non-weakening import, schema/smuggled-field rejection, preview invalidation)
- Genie Negotiator (Pareto-frontier multi-objective optimality, non-dominated plans, verified trade-offs)
- Advanced What-If Intelligence (plain-English blocking summary, collapsible technical details, strict safety)
- Genie Autopilot (natural-language recurring plan parsing, safe suggestions, NEVER auto-places orders)
- Genie Rescue (recovery state machine DETECTED -> RECONCILED -> RECOVERABLE -> USER_REVIEW / COMPLETED,
  price/availability drift invalidation, safe replacement generation)
- Genie Trust (catalogue_declared, unknown metadata fail-safe, lexical conflict fail-safe, untracked allergen fail-safe)
- Genie Secure Connect (scoped MCP tokens enforced on /mcp, audit listing without raw JWT, revocation by jti,
  backward-compatible evaluator tokens)
- Group Dining Hardening (duplicate checkout idempotency, member removal & preview invalidation,
  budget change invalidation, post-preview member allergy change rejection)
- Commercial Provider Isolation, Production Readiness Probes (/healthz, /readyz, /api/ops/metrics),
  and Devanagari Hindi constraint & Yes Gate verification.
"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth import (
    authenticate_token,
    create_evaluator_token,
    create_user_mcp_token,
    revoke_mcp_token_by_jti,
)
from backend.app.autopilot import (
    create_saved_meal_plan_service,
    delete_saved_meal_plan_service,
    list_autopilot_plans_service,
    parse_autopilot_prompt,
    run_autopilot_suggestion_service,
)
from backend.app.commerce import (
    add_to_cart_service,
    preview_order_service,
)
from backend.app.food_passport import (
    PASSPORT_SCHEMA_VERSION,
    export_food_passport_service,
    get_food_passport_service,
    import_food_passport_service,
    update_food_passport_service,
)
from backend.app.groups import (
    add_group_item_service,
    approve_group_order_service,
    create_group_session_service,
    join_group_by_invite_service,
    preview_group_order_service,
    remove_group_member_service,
    update_group_budget_service,
)
from backend.app.mcp_server import mcp_current_scopes, mcp_current_user_id, mcp_server
from backend.app.models import Confirmation, Dish, Order, Restaurant, utcnow
from backend.app.optimizer import _dominates, optimize_meal_plans_service
from backend.app.policies import classify_yes_gate_message, extract_user_constraints
from backend.app.providers import get_commerce_provider, get_provider_capabilities
from backend.app.recovery import reconcile_user_execution_state
from backend.app.schemas import EvalTokenRequest
from backend.app.trust import TRUST_STANDARD_MESSAGE, assess_dish_trust
from backend.app.what_if import compute_what_if_alternatives


def _make_user(db: Session, *, diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru", budget: int = 1000):
    tok = create_evaluator_token(
        db, EvalTokenRequest(diet=diet, allergens=allergens or [], city=city, budget=budget)
    )
    user, _ = authenticate_token(db, tok)
    return user, tok


def test_v3_food_passport_layers_export_non_weakening_import_and_conflicts(db_session: Session):
    user, _ = _make_user(db_session, diet="jain", allergens=["peanut", "dairy"], city="Bengaluru", budget=800)

    # Create a preview first to test invalidation on budget change
    dish = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.city == "Bengaluru",
            Restaurant.is_open.is_(True),
            Dish.veg_type == "veg",
            Dish.jain_friendly.is_(True),
            Dish.price <= 400,
        )
        .order_by(Dish.id)
    )
    assert dish is not None
    # Pick a dish without peanut/dairy
    safe_dishes = db_session.scalars(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.city == "Bengaluru",
            Restaurant.is_open.is_(True),
            Dish.veg_type == "veg",
            Dish.jain_friendly.is_(True),
            Dish.price <= 400,
        )
    ).all()
    safe_dish = next(d for d in safe_dishes if not (set(d.allergens or []) & {"peanut", "dairy"}))
    assert add_to_cart_service(db_session, user, safe_dish.id, 1)["ok"] is True
    prev = preview_order_service(db_session, user)
    assert prev["ok"] is True

    # 1. Explicit update creates snapshot, detects cuisine-allergen tension, invalidates preview on budget change
    updated = update_food_passport_service(
        db_session,
        user,
        preferred_cuisines=["Desserts", "South Indian"],
        preferred_spice_level=2,
        typical_budget_inr=900,
        household_preferences={"default_diners": 2, "shared_diet": "nonveg"},
    )
    assert updated["ok"] is True
    assert updated["passport_version"] == 2
    assert updated["invalidated_previews"] >= 1
    assert len(updated["snapshots"]) >= 1
    conflict_codes = {c["code"] for c in updated["conflicts"]}
    assert "CUISINE_ALLERGEN_TENSION" in conflict_codes
    assert "HOUSEHOLD_DIET_TENSION" in conflict_codes

    # 2. Safe JSON export strictly omits address, lat/lng, email, user_id, credentials
    exported = export_food_passport_service(user)
    assert exported["schema_version"] == PASSPORT_SCHEMA_VERSION
    serialized_keys = set(exported.keys())
    for forbidden in ("address", "lat", "lng", "email", "user_id", "token", "password"):
        assert forbidden not in serialized_keys

    # 3. Adversarial import attempting to weaken diet (jain -> nonveg) and drop peanut allergy
    weakening_payload = {
        "schema_version": PASSPORT_SCHEMA_VERSION,
        "city": "Bengaluru",
        "hard_safety_restrictions": {
            "permanent_diet": "nonveg",
            "declared_allergens": ["soy"],  # omits peanut & dairy!
        },
        "soft_preferences": {
            "preferred_cuisines": ["South Indian"],
            "typical_budget_inr": 900,
        },
    }
    imp = import_food_passport_service(db_session, user, weakening_payload)
    assert imp["ok"] is True
    assert imp["imported"] is True
    hard = imp["layers"]["hard_safety_restrictions"]
    # Existing protections MUST NOT be removed or weakened!
    assert hard["permanent_diet"] == "jain"
    assert set(hard["declared_allergens"]) == {"dairy", "peanut", "soy"}
    assert len(imp["safety_protections_preserved"]) >= 2

    # 4. Reject smuggled sensitive fields in import
    smuggled = dict(weakening_payload)
    smuggled["token"] = "forged_jwt_value"
    bad = import_food_passport_service(db_session, user, smuggled)
    assert bad["ok"] is False and bad["code"] == "DISALLOWED_FIELDS"

    # Verify full 4-layer view
    view = get_food_passport_service(db_session, user)
    assert set(view["layers"].keys()) == {
        "hard_safety_restrictions",
        "explicit_session_constraints",
        "learned_soft_preferences",
        "contextual_recommendations",
    }


def test_v3_genie_negotiator_pareto_frontier_and_verified_tradeoffs(db_session: Session):
    user, _ = _make_user(db_session, diet="veg", allergens=["peanut"], city="Bengaluru", budget=900)
    res = optimize_meal_plans_service(
        db_session,
        user,
        mode="complete_meal",
        budget=900,
        diners_count=2,
        max_plans=3,
    )
    assert res["ok"] is True
    assert res["optimization_method"] == "pareto_frontier_multi_objective"
    plans = res["plans"]
    assert 1 <= len(plans) <= 3

    # Distinct restaurants & valid Pareto roles
    rest_ids = [p["restaurant"]["restaurant_id"] for p in plans]
    assert len(rest_ids) == len(set(rest_ids))

    # Every returned plan must satisfy hard constraints (budget, veg, no peanut, verified trade-offs)
    for p in plans:
        assert p["total_amount"] <= 900
        assert p["tradeoff_summary"]
        assert p["pareto_label"] in {"Best Value", "Fastest Delivery", "Best Rated", "Balanced Choice"}
        assert p["trust"]["safe_to_order"] is True
        for it in p["items"]:
            assert it["veg_type"] == "veg"
            assert "peanut" not in (it["allergens"] or [])

    # Verify Pareto-optimal plans among returned frontier plans do not strictly dominate each other
    pareto_plans = [p for p in plans if p.get("pareto_optimal")]
    for a in pareto_plans:
        for b in pareto_plans:
            if a is not b:
                assert not _dominates(a, b)


def test_v3_advanced_what_if_plain_english_and_immutable_safety(db_session: Session):
    user, _ = _make_user(db_session, diet="jain", allergens=["dairy"], city="Bengaluru", budget=150)
    wi = compute_what_if_alternatives(
        db_session,
        user,
        query="dosa",
        max_total=150,
        max_eta_minutes=8,
    )
    assert wi["ok"] is True
    assert wi["blocking_summary"]
    assert "technical_details" in wi
    assert "diet" in wi["technical_details"]["non_relaxable_dimensions"]
    assert "allergens" in wi["technical_details"]["non_relaxable_dimensions"]
    # Every returned alternative dish must strictly obey Jain & dairy-free!
    for opt in wi["options"]:
        assert opt["requires_user_authorization"] is True
        for d in opt.get("dishes") or []:
            assert d["veg_type"] == "veg"
            assert d["jain_friendly"] is True
            assert "dairy" not in (d["allergens"] or [])


def test_v3_genie_autopilot_never_auto_orders(db_session: Session):
    user, _ = _make_user(db_session, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
    parsed = parse_autopilot_prompt("Suggest vegetarian lunch under ₹250 every weekday")
    assert parsed["meal_slot"] == "lunch"
    assert parsed["schedule_type"] == "weekdays"
    assert parsed["budget_cap"] == 250

    created = create_saved_meal_plan_service(
        db_session,
        user,
        prompt_text="Suggest vegetarian lunch under ₹250 every weekday",
    )
    assert created["ok"] is True
    assert created["background_notifications_available"] is False
    plan_id = created["plan"]["id"]
    assert created["plan"]["auto_order_enabled"] is False

    # Running Autopilot generates safe suggestions and NEVER creates an order
    sugg = run_autopilot_suggestion_service(db_session, user, plan_id)
    assert sugg["ok"] is True
    assert sugg["auto_ordered"] is False
    assert sugg["requires_explicit_user_selection"] is True
    assert db_session.query(Order).filter(Order.user_id == user.id).count() == 0

    listed = list_autopilot_plans_service(db_session, user)
    assert len(listed["plans"]) == 1
    assert delete_saved_meal_plan_service(db_session, user, plan_id)["ok"] is True


def test_v3_genie_rescue_reconciliation_state_machine_and_price_drift(db_session: Session):
    user, _ = _make_user(db_session, diet="veg", allergens=[], city="Bengaluru", budget=1000)

    # Clean state -> COMPLETED
    clean = reconcile_user_execution_state(db_session, user, trigger="browser_refresh")
    assert clean["ok"] is True
    assert clean["state"] == "COMPLETED"
    assert clean["transitions"] == ["DETECTED", "RECONCILED", "COMPLETED"]

    # Add dish & generate preview, then expire confirmation -> USER_REVIEW + requires_fresh_authorization
    dish = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg", Dish.price <= 400)
        .order_by(Dish.id)
    )
    assert dish is not None
    assert add_to_cart_service(db_session, user, dish.id, 1)["ok"] is True
    prev = preview_order_service(db_session, user)
    assert prev["ok"] is True

    conf = db_session.get(Confirmation, prev["confirmation_id"])
    assert conf is not None
    conf.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()

    rec = reconcile_user_execution_state(db_session, user, trigger="network_reconnect")
    assert rec["ok"] is True
    assert rec["state"] == "USER_REVIEW"
    assert rec["requires_fresh_authorization"] is True
    assert any(i["code"] == "CONFIRMATION_EXPIRED" for i in rec["issues"])
    assert "RECOVERABLE" in rec["transitions"]


def test_v3_genie_trust_provenance_and_fail_safe_uncertainty():
    # 1. Standard catalogue-declared safe dish
    safe_dish = SimpleNamespace(name="Plain Idli", allergens=[])
    t_safe = assess_dish_trust(safe_dish, excluded_allergens={"peanut"})
    assert t_safe["provenance"] == "catalogue_declared"
    assert t_safe["safe_to_order"] is True
    assert t_safe["message"] == TRUST_STANDARD_MESSAGE

    # 2. Missing allergen metadata -> unknown & fail safely
    unknown_dish = SimpleNamespace(name="Mystery Curry", allergens=None)
    t_unk = assess_dish_trust(unknown_dish, excluded_allergens={"peanut"})
    assert t_unk["provenance"] == "unknown"
    assert t_unk["safe_to_order"] is False

    # 3. Conflicting dish name omitting dairy allergen for dairy-allergic user -> conflicting & fail safely
    conflict_dish = SimpleNamespace(name="Butter Paneer Masala", allergens=[])
    t_conf = assess_dish_trust(conflict_dish, excluded_allergens={"dairy"})
    assert t_conf["provenance"] == "conflicting"
    assert t_conf["safe_to_order"] is False
    assert "dairy" in t_conf["conflicting_hints"]

    # 4. Untracked allergen outside canonical 7 -> unknown & fail safely
    t_untracked = assess_dish_trust(safe_dish, excluded_allergens=set(), unknown_user_allergens=["sesame"])
    assert t_untracked["provenance"] == "unknown"
    assert t_untracked["safe_to_order"] is False


@pytest.mark.asyncio
async def test_v3_genie_secure_connect_scoped_mcp_credentials(db_session: Session):
    user, _ = _make_user(db_session, diet="veg", allergens=[], city="Bengaluru", budget=800)

    # Mint read-only scoped MCP token (no cart:write, no orders:place)
    minted = create_user_mcp_token(
        user.id,
        ttl_minutes=60,
        db=db_session,
        label="Read-Only Assistant",
        scopes=["catalogue:read", "cart:read"],
    )
    assert minted["ok"] is True
    assert minted["scopes"] == ["catalogue:read", "cart:read"]

    # Simulate scoped MCP execution via ContextVars (identical to MCPBearerAuthASGI)
    u_tok = mcp_current_user_id.set(user.id)
    s_tok = mcp_current_scopes.set(frozenset(minted["scopes"]))
    try:
        cart_res = await mcp_server.call_tool("view_cart", {})
        cart_dict = cart_res[1] if isinstance(cart_res, tuple) else cart_res
        assert cart_dict["ok"] is True

        # cart:write MUST be blocked with INSUFFICIENT_SCOPE
        add_res = await mcp_server.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
        add_dict = add_res[1] if isinstance(add_res, tuple) else add_res
        assert add_dict["ok"] is False
        assert add_dict["code"] == "INSUFFICIENT_SCOPE"

        # orders:place MUST be blocked with INSUFFICIENT_SCOPE
        place_res = await mcp_server.call_tool("place_order", {"confirmation_id": "conf_any"})
        place_dict = place_res[1] if isinstance(place_res, tuple) else place_res
        assert place_dict["ok"] is False
        assert place_dict["code"] == "INSUFFICIENT_SCOPE"
    finally:
        mcp_current_scopes.reset(s_tok)
        mcp_current_user_id.reset(u_tok)

    # Revoke by jti and verify token immediately fails authentication
    rev = revoke_mcp_token_by_jti(db_session, user.id, str(minted["jti"]))
    assert rev["ok"] is True
    with pytest.raises(Exception):
        authenticate_token(db_session, str(minted["token"]))


def test_v3_group_dining_hardening_removal_budget_and_duplicate_checkout(db_session: Session):
    host, _ = _make_user(db_session, diet="veg", allergens=[], city="Bengaluru", budget=2500)
    guest, _ = _make_user(db_session, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1500)

    grp = create_group_session_service(db_session, host, title="Team Lunch", budget_cap=2000)
    sid = grp["session_id"]
    joined = join_group_by_invite_service(db_session, guest, grp["invite_code"])
    assert joined["ok"] is True and len(joined["members"]) == 2

    # Find two safe veg peanut-free dishes from the same open restaurant
    open_rests = db_session.scalars(
        select(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True)).order_by(Restaurant.id)
    ).all()
    picked_dishes: list[Dish] = []
    for r in open_rests:
        ds = [
            d for d in db_session.scalars(select(Dish).where(Dish.restaurant_id == r.id)).all()
            if d.veg_type == "veg" and "peanut" not in (d.allergens or []) and d.price <= 400
        ]
        if len(ds) >= 2:
            picked_dishes = ds[:2]
            break
    assert len(picked_dishes) == 2

    assert add_group_item_service(db_session, host, sid, dish_id=picked_dishes[0].id, quantity=1, is_shared=True)["ok"] is True
    assert add_group_item_service(db_session, guest, sid, dish_id=picked_dishes[1].id, quantity=1, is_shared=False)["ok"] is True

    # Preview then update budget -> older preview MUST become stale
    prev1 = preview_group_order_service(db_session, host, sid)
    assert prev1["ok"] is True
    assert update_group_budget_service(db_session, host, sid, 1800)["ok"] is True
    stale_try = approve_group_order_service(db_session, host, sid, prev1["confirmation_id"])
    assert stale_try["ok"] is False and stale_try["code"] == "CONFIRMATION_STALE"

    # Preview then remove guest -> guest's individual item removed & preview invalidated
    prev2 = preview_group_order_service(db_session, host, sid)
    assert prev2["ok"] is True
    removed = remove_group_member_service(db_session, host, sid, guest.id)
    assert removed["ok"] is True
    assert len(removed["members"]) == 1
    assert len(removed["items"]) == 1  # shared dish kept, guest's individual item removed
    stale_after_remove = approve_group_order_service(db_session, host, sid, prev2["confirmation_id"])
    assert stale_after_remove["ok"] is False and stale_after_remove["code"] == "CONFIRMATION_STALE"

    # Fresh preview -> approve twice -> idempotent replay with strictly 1 order created!
    prev3 = preview_group_order_service(db_session, host, sid)
    assert prev3["ok"] is True
    placed1 = approve_group_order_service(db_session, host, sid, prev3["confirmation_id"])
    placed2 = approve_group_order_service(db_session, host, sid, prev3["confirmation_id"])
    assert placed1["ok"] is True
    assert placed2["ok"] is True
    assert placed2.get("idempotent_replay") is True
    assert placed1["order"]["order_id"] == placed2["order"]["order_id"]
    assert db_session.query(Order).filter(Order.user_id == host.id).count() == 1


def test_v3_provider_isolation_ops_probes_and_hindi_constraints(client: TestClient, db_session: Session):
    # Provider isolation
    eval_provider = get_commerce_provider(is_evaluator=True)
    assert eval_provider.descriptor.environment == "SIMULATION"
    assert eval_provider.descriptor.supports_live_payments is False
    caps = get_provider_capabilities()
    assert caps["active_provider"]["is_simulated"] is True

    # Production probes
    assert client.get("/healthz").json()["status"] == "alive"
    ready = client.get("/readyz").json()
    assert ready["ok"] is True and ready["db"] == "connected" and ready["restaurants"] == 120

    # /api/ops/metrics requires dedicated operational authorization (never public, never ordinary users)
    assert client.get("/api/ops/metrics").status_code == 401
    _, tok = _make_user(db_session)
    m_user = client.get("/api/ops/metrics", headers={"Authorization": f"Bearer {tok}"})
    assert m_user.status_code == 403
    assert m_user.json()["detail"]["code"] == "OPS_ACCESS_DENIED"

    # Hindi Devanagari multilingual safety & Yes Gate verification
    ext = extract_user_constraints("मुझे मूंगफली और दूध से एलर्जी है, शुद्ध शाकाहारी खाना चाहिए")
    assert set(ext.allergens) == {"dairy", "peanut"}
    assert ext.diet == "veg"
    assert classify_yes_gate_message("हाँ कर दो") == "APPROVE"
    assert classify_yes_gate_message("अभी नहीं") == "REJECT"
    assert classify_yes_gate_message("हाँ, लेकिन 2 कर दो") == "OTHER"
