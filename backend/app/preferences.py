"""Lightweight PostgreSQL-backed preference memory ("Genie remembers your usual").

Design & Safety Invariants:
- Derived purely from the authenticated user's own non-cancelled orders in PostgreSQL
  (zero vector database, zero external memory service).
- Strictly SOFT preferences: NEVER weakens or overrides diet, allergens, budget, ETA,
  city, open-restaurant status, or ConfirmLock confirmation requirements.
- Every reorder suggestion is re-validated in real time against the user's CURRENT
  EffectivePolicy and restaurant availability.
- Respects `profile.preferences_cleared_at` so the user can clear personalization
  history at any time without losing order receipts or durable allergies.
"""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.commerce import _get_or_create_cart, _safe_dish_summary
from backend.app.models import Dish, Order, Restaurant, User, utcnow
from backend.app.policies import (
    check_dish_safety,
    check_restaurant_available,
    compute_effective_policy,
    compute_eta_minutes,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _spice_label(avg_spice: float | None) -> str | None:
    if avg_spice is None:
        return None
    if avg_spice < 2.0:
        return "mild"
    if avg_spice < 3.4:
        return "medium"
    return "spicy"


def compute_user_preferences(
    db: Session,
    user: User,
    *,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Compute live soft taste preferences and currently-safe reorder suggestions from PostgreSQL."""
    profile = user.profile
    cart = _get_or_create_cart(db, user)
    policy = compute_effective_policy(profile, cart)
    cleared_at = profile.preferences_cleared_at

    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == user.id, Order.status != "CANCELLED")
        .order_by(Order.placed_at.desc())
        .limit(50)
    )
    orders = db.scalars(stmt).all()

    if cleared_at is not None:
        cleared_utc = _ensure_utc(cleared_at)
        orders = [o for o in orders if _ensure_utc(o.placed_at) > cleared_utc]

    if not orders:
        return {
            "ok": True,
            "has_history": False,
            "order_count": 0,
            "cleared_at": _ensure_utc(cleared_at).isoformat() if cleared_at else None,
            "top_dishes": [],
            "favourite_restaurants": [],
            "favourite_cuisines": [],
            "preferred_spice_level": None,
            "preferred_spice_label": None,
            "typical_spend_inr": None,
            "avg_spend_inr": None,
            "reorder_suggestions": [],
            "safety_note": (
                "Soft preferences only — never overrides your current diet, allergies, "
                "budget, city, restaurant availability, or ConfirmLock authorization."
            ),
        }

    dish_ids = {it.dish_id for o in orders for it in o.items}
    rest_ids = {o.restaurant_id for o in orders}

    dishes_by_id: dict[str, Dish] = {}
    if dish_ids:
        for d in db.scalars(select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id.in_(dish_ids))).all():
            dishes_by_id[d.id] = d

    rests_by_id: dict[str, Restaurant] = {}
    if rest_ids:
        for r in db.scalars(select(Restaurant).where(Restaurant.id.in_(rest_ids))).all():
            rests_by_id[r.id] = r

    dish_counts: Counter[str] = Counter()
    dish_last_ordered: dict[str, datetime] = {}
    dish_fallback_names: dict[str, str] = {}
    dish_fallback_rest: dict[str, str] = {}
    rest_counts: Counter[str] = Counter()
    rest_names: dict[str, str] = {}
    cuisine_counts: Counter[str] = Counter()
    spice_samples: list[int] = []
    order_totals: list[int] = []

    for o in orders:
        order_totals.append(int(o.total_amount))
        rest_counts[o.restaurant_id] += 1
        rest_names[o.restaurant_id] = o.restaurant_name
        r_obj = rests_by_id.get(o.restaurant_id)
        if r_obj is not None:
            cuisine_counts[r_obj.cuisine] += 1

        placed_utc = _ensure_utc(o.placed_at)
        for it in o.items:
            dish_counts[it.dish_id] += int(it.quantity)
            dish_fallback_names[it.dish_id] = it.dish_name
            dish_fallback_rest[it.dish_id] = o.restaurant_name
            if it.dish_id not in dish_last_ordered or placed_utc > dish_last_ordered[it.dish_id]:
                dish_last_ordered[it.dish_id] = placed_utc
            d_obj = dishes_by_id.get(it.dish_id)
            if d_obj is not None:
                spice_samples.extend([int(d_obj.spice_level)] * min(int(it.quantity), 3))

    top_dishes: list[dict[str, Any]] = []
    reorder_suggestions: list[dict[str, Any]] = []

    for did, total_qty in dish_counts.most_common(6):
        d_obj = dishes_by_id.get(did)
        r_obj = d_obj.restaurant if d_obj is not None else None
        currently_safe = False
        unavailable_reason: str | None = None
        dish_card: dict[str, Any] | None = None

        if d_obj is not None and r_obj is not None:
            avail_err = check_restaurant_available(r_obj, profile.city, now_utc)
            if avail_err is not None:
                unavailable_reason = avail_err["code"]
            else:
                safety_err = check_dish_safety(d_obj, policy)
                if safety_err is not None:
                    unavailable_reason = safety_err["code"]
                else:
                    _, _, eta = compute_eta_minutes(profile, r_obj, d_obj.prep_minutes)
                    if d_obj.price > policy.effective_budget:
                        unavailable_reason = "BUDGET_EXCEEDED"
                    elif policy.max_eta_minutes is not None and eta > policy.max_eta_minutes:
                        unavailable_reason = "ETA_EXCEEDED"
                    else:
                        currently_safe = True
                        dish_card = _safe_dish_summary(d_obj, r_obj, profile)
        else:
            unavailable_reason = "NOT_FOUND"

        top_dishes.append(
            {
                "dish_id": did,
                "name": d_obj.name if d_obj else dish_fallback_names.get(did, did),
                "restaurant_id": r_obj.id if r_obj else None,
                "restaurant_name": r_obj.name if r_obj else dish_fallback_rest.get(did, ""),
                "price": d_obj.price if d_obj else None,
                "times_ordered": total_qty,
                "last_ordered_at": dish_last_ordered[did].isoformat(),
                "currently_safe": currently_safe,
                "unavailable_reason": unavailable_reason,
            }
        )
        if currently_safe and dish_card is not None and len(reorder_suggestions) < 3:
            reorder_suggestions.append({**dish_card, "times_ordered": total_qty})

    fav_restaurants = [
        {
            "restaurant_id": rid,
            "name": rest_names.get(rid, rid),
            "cuisine": rests_by_id[rid].cuisine if rid in rests_by_id else None,
            "order_count": cnt,
            "is_open": bool(rests_by_id[rid].is_open) if rid in rests_by_id else False,
            "same_city": (rests_by_id[rid].city.lower() == profile.city.lower()) if rid in rests_by_id else False,
        }
        for rid, cnt in rest_counts.most_common(3)
    ]

    fav_cuisines = [
        {"cuisine": c, "order_count": cnt}
        for c, cnt in cuisine_counts.most_common(3)
    ]

    avg_spice = round(statistics.mean(spice_samples), 1) if spice_samples else None
    median_spend = int(round(statistics.median(order_totals))) if order_totals else None
    avg_spend = int(round(statistics.mean(order_totals))) if order_totals else None

    return {
        "ok": True,
        "has_history": True,
        "order_count": len(orders),
        "cleared_at": _ensure_utc(cleared_at).isoformat() if cleared_at else None,
        "top_dishes": top_dishes,
        "favourite_restaurants": fav_restaurants,
        "favourite_cuisines": fav_cuisines,
        "preferred_spice_level": avg_spice,
        "preferred_spice_label": _spice_label(avg_spice),
        "typical_spend_inr": median_spend,
        "avg_spend_inr": avg_spend,
        "reorder_suggestions": reorder_suggestions,
        "safety_note": (
            "Soft preferences only — never overrides your current diet, allergies, "
            "budget, city, restaurant availability, or ConfirmLock authorization."
        ),
    }


def clear_user_preferences(db: Session, user: User) -> dict[str, Any]:
    """Reset personalization history timestamp while preserving order receipts & permanent allergies."""
    now = utcnow()
    user.profile.preferences_cleared_at = now
    user.profile.updated_at = now
    db.commit()
    db.refresh(user.profile)
    return compute_user_preferences(db, user, now_utc=now)
