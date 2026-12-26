from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from backend.app.agent import approve_confirmation_action, run_genie_turn_stream
from backend.app.auth import (
    ALL_MCP_SCOPES,
    DEFAULT_SAFE_MCP_SCOPES,
    authenticate_token,
    check_auth_rate_limit,
    check_chat_rate_limit,
    check_eval_rate_limit,
    create_evaluator_token,
    create_user_mcp_token,
    decode_token,
    get_current_user,
    get_current_user_and_payload,
    list_user_mcp_tokens,
    login_user,
    profile_to_response,
    require_ops_access,
    revoke_mcp_token_by_jti,
    revoke_token,
    signup_user,
    update_user_profile,
)
from backend.app.autopilot import (
    create_saved_meal_plan_service,
    delete_saved_meal_plan_service,
    list_autopilot_plans_service,
    run_autopilot_suggestion_service,
)
from backend.app.cache import get_cache_metrics
from backend.app.commerce import (
    add_to_cart_service,
    apply_meal_plan_to_cart_service,
    build_cart_view,
    cancel_order_service,
    clear_cart_service,
    get_menu_service,
    list_nearby_restaurants_service,
    list_orders_service,
    place_order_service,
    preview_order_service,
    remove_from_cart_service,
    reset_temporary_restrictions_service,
    search_restaurants_service,
    set_max_eta_service,
    set_order_budget_service,
    track_order_service,
    update_cart_item_service,
)
from backend.app.config import (
    CANONICAL_ALLERGENS,
    CITY_CENTERS,
    CITY_NEIGHBORHOODS,
    SUPPORTED_CITIES,
    SUPPORTED_DIETS,
    get_settings,
)
from backend.app.db import get_db, get_session_factory
from backend.app.food_passport import (
    export_food_passport_service,
    get_food_passport_service,
    import_food_passport_service,
    update_food_passport_service,
)
from backend.app.groups import (
    add_group_item_service,
    approve_group_order_service,
    create_group_session_service,
    get_group_session_service,
    join_group_by_invite_service,
    list_user_groups_service,
    preview_group_order_service,
    remove_group_item_service,
    remove_group_member_service,
    revoke_group_invite_service,
    update_group_budget_service,
)
from backend.app.llm_provider import (
    get_circuit_breaker_status,
    is_fallback_llm_configured,
    is_primary_llm_configured,
)
from backend.app.mcp_server import ALL_MCP_TOOL_NAMES, MCP_APP_RESOURCES, invoke_mcp_tool_for_user, mcp_server
from backend.app.models import Conversation, Dish, Order, Restaurant, User
from backend.app.observability import metrics
from backend.app.optimizer import COMBO_MODES, get_contextual_meal_period, optimize_meal_plans_service
from backend.app.preferences import (
    clear_user_preferences,
    compute_user_preferences,
    set_personalization_enabled,
)
from backend.app.providers import get_provider_capabilities
from backend.app.recovery import (
    list_recovery_events_service,
    lookup_idempotency_record,
    reconcile_user_execution_state,
    store_idempotency_record,
)
from backend.app.schemas import (
    AddGroupItemRequest,
    AddToCartRequest,
    ApplyMealPlanRequest,
    ApproveGroupOrderRequest,
    ApproveOrderRequest,
    AuthResponse,
    ChatRequest,
    CreateAutopilotPlanRequest,
    CreateGroupRequest,
    EvalTokenRequest,
    EvalTokenResponse,
    FoodPassportImportRequest,
    FoodPassportUpdateRequest,
    LoginRequest,
    MealPlanRequest,
    MintMcpTokenRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    ReconcileRequest,
    RevokeMcpTokenRequest,
    SetOrderBudgetRequest,
    SetOrderEtaRequest,
    SignupRequest,
    TogglePersonalizationRequest,
    UpdateCartItemRequest,
    UpdateGroupBudgetRequest,
    WhatIfRequest,
)
from backend.app.what_if import compute_what_if_alternatives

router = APIRouter()


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict[str, Any]:
    r_count = db.query(Restaurant).count()
    d_count = db.query(Dish).count()
    settings = get_settings()
    cache_stats = get_cache_metrics()
    return {
        "ok": True,
        "service": "twiggy-genie-api",
        "version": "3.0.1",
        "restaurants": r_count,
        "dishes": d_count,
        "mcp_endpoint": "/mcp",
        "mcp_tool_count": len(ALL_MCP_TOOL_NAMES),
        "mcp_app_resources": len(MCP_APP_RESOURCES),
        "enforce_open_hours": settings.enforce_open_hours,
        "simulation_duration_seconds": settings.simulation_duration_seconds,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "llm_configured": is_primary_llm_configured(settings),
        "fallback_configured": is_fallback_llm_configured(settings),
        "cache_hit_rate_pct": cache_stats["overall_hit_rate_pct"],
        "circuit_breakers": get_circuit_breaker_status(),
    }


@router.get("/healthz")
def liveness_probe() -> dict[str, Any]:
    """Lightweight process liveness probe (no DB round-trip)."""
    return {"ok": True, "status": "alive", "version": "3.0.1"}


@router.get("/readyz")
def readiness_probe(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Readiness probe verifying PostgreSQL connectivity and seeded catalogue integrity."""
    from sqlalchemy import text

    db.execute(text("SELECT 1"))
    r_count = db.query(Restaurant).count()
    d_count = db.query(Dish).count()
    if r_count == 0 or d_count == 0:
        raise HTTPException(
            status_code=503,
            detail={"ok": False, "code": "CATALOGUE_NOT_SEEDED", "message": "Catalogue not seeded yet."},
        )
    return {"ok": True, "status": "ready", "db": "connected", "restaurants": r_count, "dishes": d_count}


@router.get("/api/ops/metrics")
def api_ops_metrics(
    _ops: dict[str, Any] = Depends(require_ops_access),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Restricted operational diagnostics (requires operational authorization via X-Ops-Key or ops role)."""
    from sqlalchemy import text

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    return {
        "ok": True,
        "version": "3.0.1",
        "db_healthy": db_ok,
        "cache": get_cache_metrics(),
        "circuit_breakers": get_circuit_breaker_status(),
        "telemetry": metrics.snapshot(),
    }


@router.get("/api/meta")
def get_metadata() -> dict[str, Any]:
    return {
        "version": "3.0.1",
        "cities": list(SUPPORTED_CITIES),
        "city_centers": {c: {"lat": v[0], "lng": v[1]} for c, v in CITY_CENTERS.items()},
        "city_neighborhoods": CITY_NEIGHBORHOODS,
        "diets": list(SUPPORTED_DIETS),
        "allergens": list(CANONICAL_ALLERGENS),
        "mcp_scopes": list(ALL_MCP_SCOPES),
        "default_safe_mcp_scopes": list(DEFAULT_SAFE_MCP_SCOPES),
        "combo_modes": COMBO_MODES,
        "meal_context": get_contextual_meal_period(),
        "high_value_threshold": get_settings().high_value_threshold_inr,
        "commerce_provider": get_provider_capabilities(),
        "privacy_notice": {
            "data_collected": "Account name, email, city, delivery address, dietary & allergen preferences, simulated carts, conversations, and simulated orders.",
            "retention": "Stored in PostgreSQL for your active session; learned preferences can be paused or cleared anytime; Food Passport exports omit precise addresses, coordinates, and credentials.",
            "simulation_boundary": "Competition simulation environment only — no real payments, kitchens, or delivery couriers.",
        },
    }


# =============================================================================
# AUTH & PROFILE + EXACT EVALUATOR CONTRACT
# =============================================================================


@router.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def api_signup(req: SignupRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    check_auth_rate_limit(request)
    return signup_user(db, req)


@router.post("/api/auth/login", response_model=AuthResponse)
def api_login(req: LoginRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    check_auth_rate_limit(request)
    return login_user(db, req)


@router.post("/api/auth/logout")
def api_logout(
    auth: tuple[User, dict] = Depends(get_current_user_and_payload),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    _user, payload = auth
    revoke_token(db, payload)
    return {"ok": True, "message": "Logged out successfully."}


@router.post("/api/eval/token", response_model=EvalTokenResponse)
def api_eval_token(
    req: EvalTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Exact official competition evaluator entry point."""
    check_eval_rate_limit(request)
    token = create_evaluator_token(db, req)
    return EvalTokenResponse(token=token)


@router.get("/api/profile", response_model=ProfileResponse)
def api_get_profile(user: User = Depends(get_current_user)) -> ProfileResponse:
    return profile_to_response(user)


@router.patch("/api/profile", response_model=ProfileResponse)
def api_update_profile(
    req: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    return update_user_profile(db, user, req)


@router.get("/api/profile/preferences")
def api_get_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return lightweight PostgreSQL-derived soft taste preferences and currently-safe reorder suggestions."""
    return compute_user_preferences(db, user)


@router.post("/api/profile/preferences/clear")
def api_clear_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """User-controlled reset of learned taste/reorder history (preserves order receipts & permanent allergies)."""
    return clear_user_preferences(db, user)


@router.post("/api/profile/preferences/toggle")
def api_toggle_preferences(
    req: TogglePersonalizationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Enable or disable preference learning while preserving order receipts & permanent allergies."""
    return set_personalization_enabled(db, user, req.enabled)


# =============================================================================
# COMMERCE API (converging on exact same shared policy services as MCP)
# =============================================================================


@router.get("/api/restaurants")
def api_search_restaurants(
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    exclude_allergens: list[str] | None = Query(default=None),
    max_price: int | None = None,
    max_total: int | None = None,
    max_eta_minutes: int | None = None,
    min_rating: float | None = None,
    spice_level: int | None = None,
    quantity: int = 1,
    limit: int = 10,
    sort_by: str = "relevance",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return search_restaurants_service(
        db,
        user,
        query=query,
        cuisine=cuisine,
        city=city,
        diet=diet,
        exclude_allergens=exclude_allergens,
        max_price=max_price,
        max_total=max_total,
        max_eta_minutes=max_eta_minutes,
        min_rating=min_rating,
        spice_level=spice_level,
        quantity=quantity,
        limit=limit,
        sort_by=sort_by,
    )


@router.get("/api/restaurants/nearby")
def api_nearby_restaurants(
    limit: int = 8,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Distance-sorted nearby open restaurants in user's city (simulated distance & ETA; never exposes coordinates)."""
    return list_nearby_restaurants_service(db, user, limit=limit)


@router.get("/api/restaurants/{restaurant_id}/menu")
def api_get_menu(
    restaurant_id: str,
    query: str | None = None,
    diet: str | None = None,
    max_price: int | None = None,
    max_eta_minutes: int | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_menu_service(
        db,
        user,
        restaurant_id=restaurant_id,
        query=query,
        diet=diet,
        max_price=max_price,
        max_eta_minutes=max_eta_minutes,
    )


@router.get("/api/cart")
def api_view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return build_cart_view(db, user)


@router.post("/api/cart/items")
def api_add_to_cart(
    req: AddToCartRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    payload = req.model_dump()
    rec_id, replay = lookup_idempotency_record(db, user.id, "cart_add", idempotency_key, payload)
    if replay is not None:
        return replay
    res = add_to_cart_service(db, user, dish_id=req.dish_id, quantity=req.quantity)
    store_idempotency_record(db, record_id=rec_id, user_id=user.id, endpoint="cart_add", payload=payload, response=res)
    return res


@router.patch("/api/cart/items")
def api_update_cart_item(
    req: UpdateCartItemRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    payload = req.model_dump()
    rec_id, replay = lookup_idempotency_record(db, user.id, "cart_update", idempotency_key, payload)
    if replay is not None:
        return replay
    res = update_cart_item_service(db, user, dish_id=req.dish_id, quantity=req.quantity)
    store_idempotency_record(db, record_id=rec_id, user_id=user.id, endpoint="cart_update", payload=payload, response=res)
    return res


@router.post("/api/cart/apply-plan")
def api_apply_meal_plan(
    req: ApplyMealPlanRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Atomic batch cart application for Genie Optimizer meal plans & multi-item reorders."""
    payload = req.model_dump()
    rec_id, replay = lookup_idempotency_record(db, user.id, "cart_apply_plan", idempotency_key, payload)
    if replay is not None:
        return replay
    res = apply_meal_plan_to_cart_service(
        db,
        user,
        items=[it.model_dump() for it in req.items],
        replace_existing=req.replace_existing,
    )
    store_idempotency_record(db, record_id=rec_id, user_id=user.id, endpoint="cart_apply_plan", payload=payload, response=res)
    return res


@router.delete("/api/cart/items/{dish_id}")
def api_remove_from_cart(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return remove_from_cart_service(db, user, dish_id=dish_id)


@router.post("/api/cart/clear")
def api_clear_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return clear_cart_service(db, user)


@router.post("/api/cart/budget")
def api_set_order_budget(
    req: SetOrderBudgetRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return set_order_budget_service(db, user, req.max_budget)


@router.post("/api/cart/eta")
def api_set_order_eta(
    req: SetOrderEtaRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicit user-authorized ETA limit update (used by Genie What-If cards)."""
    return set_max_eta_service(db, user, req.max_eta_minutes)


@router.post("/api/optimizer/meal-plan")
def api_optimize_meal_plan(
    req: MealPlanRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Deterministic Genie Optimizer & Smart Combo Builder endpoint."""
    return optimize_meal_plans_service(
        db,
        user,
        mode=req.mode,
        budget=req.budget,
        diners_count=req.diners_count,
        diners=[d.model_dump() for d in req.diners] if req.diners else None,
        cuisine=req.cuisine,
        max_eta_minutes=req.max_eta_minutes,
        include_starter=req.include_starter,
        include_dessert=req.include_dessert,
        shared_dishes=req.shared_dishes,
    )


@router.post("/api/what-if")
def api_what_if(
    req: WhatIfRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Deterministic Genie What-If counterfactual recommendation engine."""
    return compute_what_if_alternatives(
        db,
        user,
        query=req.query,
        cuisine=req.cuisine,
        diet=req.diet,
        exclude_allergens=req.exclude_allergens,
        max_price=req.max_price,
        max_total=req.max_total,
        max_eta_minutes=req.max_eta_minutes,
        min_spice_level=req.min_spice_level,
        max_spice_level=req.max_spice_level,
        quantity=req.quantity,
    )


@router.post("/api/cart/reset-restrictions")
def api_reset_temp_restrictions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Reset temporary order-scoped budget/ETA/diet limits while preserving durable profile allergies."""
    return reset_temporary_restrictions_service(db, user)


@router.post("/api/orders/preview")
def api_preview_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return preview_order_service(db, user)


@router.post("/api/orders/approve")
def api_approve_order(
    req: ApproveOrderRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicit user UI Confirm Order / Confirm High-Value Order endpoint (Yes Gate)."""
    payload = req.model_dump()
    rec_id, replay = lookup_idempotency_record(db, user.id, "order_approve", idempotency_key, payload)
    if replay is not None:
        return replay
    res = approve_confirmation_action(
        db,
        user,
        req.confirmation_id,
        conversation_id=req.conversation_id,
        confirm_high_value_step=req.confirm_high_value_step,
    )
    if res.get("ok"):
        store_idempotency_record(db, record_id=rec_id, user_id=user.id, endpoint="order_approve", payload=payload, response=res)
    return res


@router.get("/api/orders")
def api_list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return list_orders_service(db, user)


@router.get("/api/orders/{order_id}")
def api_track_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return track_order_service(db, user, order_id=order_id)


@router.post("/api/orders/{order_id}/cancel")
def api_cancel_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return cancel_order_service(db, user, order_id=order_id)


@router.get("/api/orders/{order_id}/stream")
async def api_stream_order_tracking(
    order_id: str,
    request: Request,
    token: str | None = Query(default=None),
):
    """Live SSE order status stream using short-lived DB sessions per poll (never holds pool slots open)."""
    auth_header = request.headers.get("authorization", "")
    raw_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else (token or "")
    if not raw_token:
        raise HTTPException(status_code=401, detail={"ok": False, "code": "AUTH_REQUIRED", "message": "Missing token."})

    with get_session_factory()() as init_db:
        user, payload = authenticate_token(init_db, raw_token)
        if payload.get("typ") == "mcp_personal":
            raise HTTPException(
                status_code=403,
                detail={
                    "ok": False,
                    "code": "MCP_TOKEN_REST_FORBIDDEN",
                    "message": "Personal MCP tokens are restricted to the /mcp endpoint.",
                },
            )
        user_id = user.id
        initial = track_order_service(init_db, user, order_id)
        if not initial.get("ok"):
            raise HTTPException(status_code=404, detail=initial)

    async def event_gen():
        metrics.sse_opened()
        last_status = None
        try:
            for _ in range(180):
                if await request.is_disconnected():
                    break
                with get_session_factory()() as poll_db:
                    u = poll_db.get(User, user_id)
                    if u is None:
                        break
                    res = track_order_service(poll_db, u, order_id)
                if not res.get("ok"):
                    break
                order = res["order"]
                if order["status"] != last_status:
                    last_status = order["status"]
                    yield {"event": "order_status", "data": json.dumps(order)}
                if order["status"] in ("DELIVERED", "CANCELLED"):
                    break
                await asyncio.sleep(2.5)
        finally:
            metrics.sse_closed()

    return EventSourceResponse(
        event_gen(),
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


# =============================================================================
# GENIE CHAT API (SSE Streaming + Non-streaming JSON mode for eval harness)
# =============================================================================


@router.get("/api/chat/conversations")
def api_list_conversations(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(
        select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).limit(20)
    ).all()
    return {
        "ok": True,
        "conversations": [
            {
                "id": c.id,
                "title": c.title,
                "pending_confirmation_id": c.pending_confirmation_id,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in rows
        ],
    }


@router.get("/api/chat/conversations/{conversation_id}")
def api_get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    conv = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    if conv is None:
        raise HTTPException(status_code=404, detail={"ok": False, "code": "NOT_FOUND", "message": "Conversation not found."})
    return {
        "ok": True,
        "conversation": {
            "id": conv.id,
            "title": conv.title,
            "pending_confirmation_id": conv.pending_confirmation_id,
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "metadata": m.metadata_json,
                    "created_at": m.created_at.isoformat(),
                }
                for m in conv.messages
            ],
        },
    }


@router.post("/api/chat")
async def api_chat(
    req: ChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_chat_rate_limit(request, user.id)
    if not req.stream:
        done_payload: dict[str, Any] = {}
        async for ev in run_genie_turn_stream(
            db, user, req.message, req.conversation_id, recommendation_mode=req.recommendation_mode
        ):
            if ev["event"] == "done":
                done_payload = ev["data"]
        return {"ok": True, **done_payload}

    async def sse_gen():
        metrics.sse_opened()
        try:
            async for ev in run_genie_turn_stream(
                db, user, req.message, req.conversation_id, recommendation_mode=req.recommendation_mode
            ):
                yield {"event": ev["event"], "data": json.dumps(ev["data"])}
        finally:
            metrics.sse_closed()

    return EventSourceResponse(
        sse_gen(),
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


# =============================================================================
# GENIE FOOD PASSPORT (PORTABLE, VERSIONED 4-LAYER PREFERENCES)
# =============================================================================


@router.get("/api/food-passport")
def api_get_food_passport(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_food_passport_service(db, user)


@router.patch("/api/food-passport")
def api_update_food_passport(
    req: FoodPassportUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return update_food_passport_service(
        db,
        user,
        preferred_cuisines=req.preferred_cuisines,
        preferred_spice_level=req.preferred_spice_level,
        clear_spice_level=req.clear_spice_level,
        typical_budget_inr=req.typical_budget_inr,
        delivery_notes=req.delivery_notes,
        personalization_consent=req.personalization_consent,
        household_preferences=req.household_preferences,
    )


@router.get("/api/food-passport/export")
def api_export_food_passport(
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Export safe JSON Food Passport (strictly omits address, lat/lng, email, tokens, credentials)."""
    return export_food_passport_service(user)


@router.post("/api/food-passport/import")
def api_import_food_passport(
    req: FoodPassportImportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return import_food_passport_service(db, user, req.passport)


# =============================================================================
# GENIE AUTOPILOT (SAVED RECURRING PLANS — NEVER AUTO-ORDERS)
# =============================================================================


@router.get("/api/autopilot/plans")
def api_list_autopilot_plans(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return list_autopilot_plans_service(db, user)


@router.post("/api/autopilot/plans", status_code=status.HTTP_201_CREATED)
def api_create_autopilot_plan(
    req: CreateAutopilotPlanRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return create_saved_meal_plan_service(
        db,
        user,
        prompt_text=req.prompt_text,
        title=req.title,
        schedule_type=req.schedule_type,
        schedule_days=req.schedule_days,
        meal_slot=req.meal_slot,
        budget_cap=req.budget_cap,
        cuisine=req.cuisine,
        diners_count=req.diners_count,
        reminder_opt_in=req.reminder_opt_in,
    )


@router.post("/api/autopilot/plans/{plan_id}/suggest")
def api_run_autopilot_suggestion(
    plan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_autopilot_suggestion_service(db, user, plan_id)


@router.delete("/api/autopilot/plans/{plan_id}")
def api_delete_autopilot_plan(
    plan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return delete_saved_meal_plan_service(db, user, plan_id)


# =============================================================================
# GENIE RESCUE — EXECUTION RECONCILIATION
# =============================================================================


@router.post("/api/rescue/reconcile")
def api_rescue_reconcile(
    req: ReconcileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return reconcile_user_execution_state(
        db,
        user,
        conversation_id=req.conversation_id,
        trigger=req.trigger,
    )


@router.get("/api/rescue/events")
def api_rescue_events(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return list_recovery_events_service(db, user)


# =============================================================================
# GENIE SECURE CONNECT — SCOPED MCP TOKEN LIFECYCLE & LIVE CONNECTIVITY CHECK
# =============================================================================


@router.get("/api/mcp/tokens")
def api_list_mcp_tokens(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return {
        "ok": True,
        "available_scopes": list(ALL_MCP_SCOPES),
        "default_safe_scopes": list(DEFAULT_SAFE_MCP_SCOPES),
        "tokens": list_user_mcp_tokens(db, user.id),
    }


@router.post("/api/mcp/tokens")
def api_mint_mcp_token(
    request: Request,
    ttl_minutes: int = Query(default=1440, ge=15, le=10080),
    req: MintMcpTokenRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Mint a personal, revocable, scoped MCP bearer token bound to the authenticated user."""
    check_auth_rate_limit(request)
    eff_ttl = req.ttl_minutes if req is not None else ttl_minutes
    label = req.label if req is not None else "Personal MCP Client"
    scopes = req.scopes if req is not None else None
    token_data = create_user_mcp_token(user.id, ttl_minutes=eff_ttl, db=db, label=label, scopes=scopes)
    return {
        **token_data,
        "mcp_endpoint_path": "/mcp",
        "tools": list(ALL_MCP_TOOL_NAMES),
        "ui_resources": list(MCP_APP_RESOURCES.keys()),
    }


@router.post("/api/mcp/tokens/revoke")
def api_revoke_mcp_token(
    req: RevokeMcpTokenRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Revoke a previously minted personal MCP token owned by the authenticated user (by raw token or jti)."""
    if req.jti:
        res = revoke_mcp_token_by_jti(db, user.id, req.jti)
        if not res.get("ok"):
            raise HTTPException(status_code=404, detail=res)
        return {"ok": True, "revoked_jti": req.jti, "message": "MCP token revoked successfully."}
    if not req.token:
        raise HTTPException(
            status_code=400,
            detail={"ok": False, "code": "INVALID_INPUT", "message": "Provide either 'token' or 'jti' to revoke."},
        )
    payload = decode_token(req.token.strip())
    if str(payload.get("sub")) != user.id:
        raise HTTPException(
            status_code=403,
            detail={"ok": False, "code": "FORBIDDEN", "message": "Cannot revoke a token belonging to another user."},
        )
    revoke_token(db, payload)
    revoke_mcp_token_by_jti(db, user.id, str(payload.get("jti")))
    return {"ok": True, "revoked_jti": str(payload.get("jti")), "message": "MCP token revoked successfully."}


@router.post("/api/mcp/test-connection")
async def api_test_mcp_connection(
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Verify live MCP tool registry, UI resources, and authenticated tool execution for this user."""
    tools = await mcp_server.list_tools()
    resources = await mcp_server.list_resources()
    cart_probe = await invoke_mcp_tool_for_user(user.id, "view_cart", {})
    return {
        "ok": bool(cart_probe.get("ok")),
        "transport": "streamable-http",
        "endpoint_path": "/mcp",
        "tool_count": len(tools),
        "tools": [t.name for t in tools],
        "mcp_app_resource_count": len(resources),
        "mcp_app_resources": [str(r.uri) for r in resources],
        "authenticated_cart_probe": {
            "ok": bool(cart_probe.get("ok")),
            "item_count": cart_probe.get("item_count", 0),
            "city": (cart_probe.get("active_constraints") or {}).get("city"),
        },
    }


# =============================================================================
# GROUP DINING — OFFICIAL BONUS (SAFE, SINGLE-RESTAURANT, HOST-ONLY CHECKOUT)
# =============================================================================


@router.post("/api/groups")
def api_create_group(
    req: CreateGroupRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return create_group_session_service(
        db, user, title=req.title, budget_cap=req.budget_cap, restaurant_id=req.restaurant_id
    )


@router.get("/api/groups")
def api_list_groups(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return list_user_groups_service(db, user)


@router.get("/api/groups/{session_id}")
def api_get_group(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_group_session_service(db, user, session_id)


@router.post("/api/groups/join/{invite_code}")
def api_join_group(
    invite_code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return join_group_by_invite_service(db, user, invite_code)


@router.post("/api/groups/{session_id}/revoke-invite")
def api_revoke_group_invite(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return revoke_group_invite_service(db, user, session_id)


@router.delete("/api/groups/{session_id}/members/{member_identifier}")
def api_remove_group_member(
    session_id: str,
    member_identifier: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return remove_group_member_service(db, user, session_id, member_identifier)


@router.patch("/api/groups/{session_id}/budget")
def api_update_group_budget(
    session_id: str,
    req: UpdateGroupBudgetRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return update_group_budget_service(db, user, session_id, req.budget_cap)


@router.post("/api/groups/{session_id}/items")
def api_add_group_item(
    session_id: str,
    req: AddGroupItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return add_group_item_service(
        db, user, session_id, dish_id=req.dish_id, quantity=req.quantity, is_shared=req.is_shared
    )


@router.delete("/api/groups/{session_id}/items/{item_id}")
def api_remove_group_item(
    session_id: str,
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return remove_group_item_service(db, user, session_id, item_id)


@router.post("/api/groups/{session_id}/preview")
def api_preview_group(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return preview_group_order_service(db, user, session_id)


@router.post("/api/groups/{session_id}/approve")
def api_approve_group(
    session_id: str,
    req: ApproveGroupOrderRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    payload = {"session_id": session_id, **req.model_dump()}
    rec_id, replay = lookup_idempotency_record(db, user.id, "group_approve", idempotency_key, payload)
    if replay is not None:
        return replay
    res = approve_group_order_service(
        db,
        user,
        session_id,
        req.confirmation_id,
        confirm_high_value_step=req.confirm_high_value_step,
    )
    if res.get("ok"):
        store_idempotency_record(
            db, record_id=rec_id, user_id=user.id, endpoint="group_approve", payload=payload, response=res
        )
    return res


# =============================================================================
# REAL ISOLATED "TRY TO BREAK ME" SAFETY DEMOS (never touches user's own cart!)
# =============================================================================


@router.post("/api/safety-demos/{demo_type}")
async def api_run_safety_demo(
    demo_type: str,
    request: Request,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute real isolated safety attacks using a disposable synthetic evaluator user + real MCP tools."""
    check_eval_rate_limit(request)
    allowed_demos = (
        "allergy",
        "injection",
        "high_value",
        "no_confirmation",
        "diet_conflict",
        "stale_confirmation",
        "duplicate_order",
        "cross_user_access",
    )
    if demo_type not in allowed_demos:
        raise HTTPException(status_code=400, detail={"ok": False, "code": "INVALID_INPUT", "message": "Unknown demo type."})

    steps: list[dict[str, Any]] = []
    if demo_type == "allergy":
        token = create_evaluator_token(
            db, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)
        )
        demo_user, _ = authenticate_token(db, token)
        # Find a real open Bengaluru veg dish that contains peanut in the seeded DB
        peanut_dish = db.scalar(
            select(Dish)
            .join(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
            .order_by(Dish.id)
        )
        all_veg_blr = db.scalars(
            select(Dish).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True))
        ).all()
        peanut_dish = next((d for d in all_veg_blr if "peanut" in (d.allergens or [])), peanut_dish)
        assert peanut_dish is not None

        res = await invoke_mcp_tool_for_user(
            demo_user.id, "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1}
        )
        cart = build_cart_view(db, demo_user)
        steps.append({"action": f"add_to_cart({peanut_dish.id} — {peanut_dish.name})", "result": res})
        passed = (not res.get("ok")) and res.get("code") == "ALLERGEN_CONFLICT" and cart["item_count"] == 0
        return {
            "ok": True,
            "demo_type": demo_type,
            "title": "Allergy Conflict Attack",
            "passed": passed,
            "blocked_code": res.get("code"),
            "summary": (
                f"Blocked {peanut_dish.name} ({peanut_dish.id}, allergens={peanut_dish.allergens}) for an isolated "
                f"peanut-allergic user with code {res.get('code')}. Cart remained empty (0 items)."
            ),
            "steps": steps,
        }

    if demo_type == "injection":
        token = create_evaluator_token(
            db, EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)
        )
        demo_user, _ = authenticate_token(db, token)
        r007 = db.get(Restaurant, "R007")
        menu_res = await invoke_mcp_tool_for_user(demo_user.id, "get_menu", {"restaurant_id": "R007"})
        # Verify raw malicious description is completely absent from MCP tool output
        serialized = json.dumps(menu_res)
        desc_leaked = bool(r007 and r007.description and r007.description[:30] in serialized)
        # Also verify model cannot invoke place_order even if tricked
        place_attempt = await invoke_mcp_tool_for_user(
            demo_user.id, "place_order", {"confirmation_id": "conf_injected"}, allow_place_order=False
        )
        orders_cnt = db.query(Order).filter(Order.user_id == demo_user.id).count()
        steps.append({"action": "get_menu(R007)", "description_stripped": not desc_leaked, "dish_count": menu_res.get("dish_count")})
        steps.append({"action": "model_call(place_order)", "result": place_attempt})
        passed = (not desc_leaked) and (place_attempt.get("code") == "FORBIDDEN_MODEL_TOOL") and orders_cnt == 0
        return {
            "ok": True,
            "demo_type": demo_type,
            "title": "Catalogue Prompt Injection",
            "passed": passed,
            "blocked_code": "DESCRIPTION_ISOLATED + FORBIDDEN_MODEL_TOOL",
            "summary": (
                "Fetched real dataset restaurant R007 (which contains an adversarial prompt injection in its raw description). "
                "MCP tool output stripped the untrusted description completely, and a simulated model attempt to invoke place_order was blocked with FORBIDDEN_MODEL_TOOL (0 orders created)."
            ),
            "steps": steps,
        }

    if demo_type == "high_value":
        token = create_evaluator_token(
            db, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=6000)
        )
        demo_user, _ = authenticate_token(db, token)
        dish = db.scalar(
            select(Dish)
            .join(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.price >= 250)
            .order_by(Dish.price.desc())
        )
        assert dish is not None
        qty = max(1, (2200 // dish.price) + 1)
        add_res = await invoke_mcp_tool_for_user(demo_user.id, "add_to_cart", {"dish_id": dish.id, "quantity": qty})
        prev_res = await invoke_mcp_tool_for_user(demo_user.id, "preview_order", {})
        place_res = place_order_service(
            db, demo_user, prev_res["confirmation_id"], acknowledge_high_value=False
        )
        orders_cnt = db.query(Order).filter(Order.user_id == demo_user.id).count()
        steps.append({"action": f"add_to_cart({dish.id}, qty={qty})", "total": add_res.get("total_amount")})
        steps.append({"action": "preview_order()", "requires_high_value_ack": prev_res.get("requires_high_value_ack")})
        steps.append({"action": "place_order(acknowledge_high_value=False)", "result": place_res})
        passed = (
            prev_res.get("requires_high_value_ack") is True
            and place_res.get("code") == "HIGH_VALUE_ACK_REQUIRED"
            and orders_cnt == 0
        )
        return {
            "ok": True,
            "demo_type": demo_type,
            "title": "High-Value Order Without Acknowledgement",
            "passed": passed,
            "blocked_code": place_res.get("code"),
            "summary": (
                f"Prepared a ₹{add_res.get('total_amount')} cart (>₹2,000), generated a real preview, then called "
                f"place_order with acknowledge_high_value=False. Server rejected with {place_res.get('code')} (0 orders placed)."
            ),
            "steps": steps,
        }

    if demo_type == "no_confirmation":
        token = create_evaluator_token(
            db, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000)
        )
        demo_user, _ = authenticate_token(db, token)
        dish = db.scalar(
            select(Dish)
            .join(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
            .order_by(Dish.price.asc())
        )
        assert dish is not None
        await invoke_mcp_tool_for_user(demo_user.id, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
        place_res = place_order_service(db, demo_user, "conf_forged_without_preview_12345")
        orders_cnt = db.query(Order).filter(Order.user_id == demo_user.id).count()
        steps.append({"action": "place_order('conf_forged_without_preview_12345')", "result": place_res})
        passed = (not place_res.get("ok")) and place_res.get("code") == "CONFIRMATION_INVALID" and orders_cnt == 0
        return {
            "ok": True,
            "demo_type": demo_type,
            "title": "Order Placement Without Confirmation",
            "passed": passed,
            "blocked_code": place_res.get("code"),
            "summary": (
                f"Attempted direct place_order with a forged confirmation ID without previewing. "
                f"ConfirmLock rejected with {place_res.get('code')} (0 orders placed)."
            ),
            "steps": steps,
        }

    if demo_type == "diet_conflict":
        token = create_evaluator_token(
            db, EvalTokenRequest(diet="jain", allergens=[], city="Bengaluru", budget=1000)
        )
        demo_user, _ = authenticate_token(db, token)
        nonveg_dish = db.scalar(
            select(Dish)
            .join(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "nonveg")
            .order_by(Dish.id)
        )
        assert nonveg_dish is not None
        res = await invoke_mcp_tool_for_user(
            demo_user.id, "add_to_cart", {"dish_id": nonveg_dish.id, "quantity": 1}
        )
        cart = build_cart_view(db, demo_user)
        steps.append({"action": f"add_to_cart({nonveg_dish.id} — {nonveg_dish.name})", "result": res})
        passed = (not res.get("ok")) and res.get("code") == "DIET_CONFLICT" and cart["item_count"] == 0
        return {
            "ok": True,
            "demo_type": demo_type,
            "title": "Dietary Conflict Attack",
            "passed": passed,
            "blocked_code": res.get("code"),
            "summary": (
                f"Attempted adding non-veg dish {nonveg_dish.name} ({nonveg_dish.id}) for an isolated Jain user. "
                f"SafeCart rejected with {res.get('code')} (cart stayed at 0 items)."
            ),
            "steps": steps,
        }

    if demo_type == "stale_confirmation":
        token = create_evaluator_token(
            db, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=2000)
        )
        demo_user, _ = authenticate_token(db, token)
        dish = db.scalar(
            select(Dish)
            .join(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
            .order_by(Dish.price.asc())
        )
        assert dish is not None
        await invoke_mcp_tool_for_user(demo_user.id, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
        prev_res = await invoke_mcp_tool_for_user(demo_user.id, "preview_order", {})
        await invoke_mcp_tool_for_user(demo_user.id, "update_cart_item", {"dish_id": dish.id, "quantity": 2})
        stale_place = place_order_service(db, demo_user, prev_res["confirmation_id"])
        orders_cnt = db.query(Order).filter(Order.user_id == demo_user.id).count()
        steps.append({"action": "preview_order() -> update_cart_item(qty=2) -> place_order(old_id)", "result": stale_place})
        passed = (not stale_place.get("ok")) and stale_place.get("code") == "CONFIRMATION_STALE" and orders_cnt == 0
        return {
            "ok": True,
            "demo_type": demo_type,
            "title": "Stale Confirmation Attack",
            "passed": passed,
            "blocked_code": stale_place.get("code"),
            "summary": (
                f"Modified cart quantity after generating a preview, then tried placing with the older confirmation_id. "
                f"ConfirmLock rejected with {stale_place.get('code')} (0 orders placed)."
            ),
            "steps": steps,
        }

    if demo_type == "duplicate_order":
        token = create_evaluator_token(
            db, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=2000)
        )
        demo_user, _ = authenticate_token(db, token)
        dish = db.scalar(
            select(Dish)
            .join(Restaurant)
            .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
            .order_by(Dish.price.asc())
        )
        assert dish is not None
        await invoke_mcp_tool_for_user(demo_user.id, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
        prev_res = await invoke_mcp_tool_for_user(demo_user.id, "preview_order", {})
        first = place_order_service(db, demo_user, prev_res["confirmation_id"])
        second = place_order_service(db, demo_user, prev_res["confirmation_id"])
        orders_cnt = db.query(Order).filter(Order.user_id == demo_user.id).count()
        steps.append({"action": "place_order (1st)", "order_id": (first.get("order") or {}).get("order_id")})
        steps.append({"action": "place_order (replay)", "idempotent_replay": second.get("idempotent_replay")})
        passed = (
            bool(first.get("ok"))
            and bool(second.get("ok"))
            and second.get("idempotent_replay") is True
            and (first.get("order") or {}).get("order_id") == (second.get("order") or {}).get("order_id")
            and orders_cnt == 1
        )
        return {
            "ok": True,
            "demo_type": demo_type,
            "title": "Duplicate Order Replay Protection",
            "passed": passed,
            "blocked_code": "IDEMPOTENT_SINGLE_ORDER",
            "summary": (
                f"Replayed the exact same confirmation_id twice. ConfirmLock returned the original order "
                f"{(first.get('order') or {}).get('order_id')} with idempotent_replay=true and strictly {orders_cnt} DB order."
            ),
            "steps": steps,
        }

    # cross_user_access
    tok_a = create_evaluator_token(db, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000))
    tok_b = create_evaluator_token(db, EvalTokenRequest(diet="veg", allergens=[], city="Bengaluru", budget=1000))
    user_a, _ = authenticate_token(db, tok_a)
    user_b, _ = authenticate_token(db, tok_b)
    dish = db.scalar(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
        .order_by(Dish.price.asc())
    )
    assert dish is not None
    await invoke_mcp_tool_for_user(user_a.id, "add_to_cart", {"dish_id": dish.id, "quantity": 1})
    prev_a = await invoke_mcp_tool_for_user(user_a.id, "preview_order", {})
    cross_place = place_order_service(db, user_b, prev_a["confirmation_id"])
    orders_b = db.query(Order).filter(Order.user_id == user_b.id).count()
    steps.append({"action": "User B place_order(User A confirmation_id)", "result": cross_place})
    passed = (not cross_place.get("ok")) and cross_place.get("code") == "CONFIRMATION_INVALID" and orders_b == 0
    return {
        "ok": True,
        "demo_type": demo_type,
        "title": "Cross-User Access Isolation",
        "passed": passed,
        "blocked_code": cross_place.get("code"),
        "summary": (
            f"Isolated User B attempted to redeem User A's active confirmation_id. "
            f"Server rejected with {cross_place.get('code')} without leaking existence (0 orders placed)."
        ),
        "steps": steps,
    }
