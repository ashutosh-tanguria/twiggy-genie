"""Genie Autopilot — proactive meal planning & saved recurring preferences.

STRICT SAFETY INVARIANTS:
- Autopilot NEVER automatically places orders, NEVER bypasses ConfirmLock, and NEVER
  creates standing purchase permissions.
- Every purchase still requires the standard preview_order -> explicit user confirmation flow.
- Honest infrastructure disclosure: this competition release runs saved recurring plans and
  in-app proactive suggestions without pretending background push/email cron daemons exist.
"""

from __future__ import annotations

import re
import secrets
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.commerce import _CUISINE_ALIASES
from backend.app.models import SavedMealPlan, User, utcnow
from backend.app.optimizer import get_contextual_meal_period, optimize_meal_plans_service
from backend.app.preferences import compute_user_preferences

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]
WEEKEND = ["sat", "sun"]
ALL_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

AUTOPILOT_SAFETY_NOTICE = (
    "Genie Autopilot suggests safe meal plans only and NEVER places orders automatically. "
    "Every order requires a fresh preview and your explicit confirmation."
)
AUTOPILOT_SCHEDULER_NOTICE = (
    "Saved recurring plans generate fresh in-app recommendations when you visit; external "
    "background push/SMS reminders are not active in this simulation environment."
)


def parse_autopilot_prompt(prompt: str, default_budget: int = 400) -> dict[str, Any]:
    """Parse natural requests like 'Suggest vegetarian lunch under ₹250 every weekday'."""
    low = (prompt or "").lower()

    # Meal slot
    meal_slot = "lunch"
    if re.search(r"\b(?:breakfast|morning|nashta)\b", low):
        meal_slot = "breakfast"
    elif re.search(r"\b(?:dinner|night|raat)\b", low):
        meal_slot = "dinner"
    elif re.search(r"\b(?:snack|evening|chai)\b", low):
        meal_slot = "evening_snacks"

    # Schedule type
    schedule_type = "weekdays"
    schedule_days = list(WEEKDAYS)
    if re.search(r"\b(?:every\s*day|daily|roz)\b", low):
        schedule_type = "daily"
        schedule_days = list(ALL_DAYS)
    elif re.search(r"\b(?:weekend|saturday|sunday)\b", low):
        schedule_type = "weekend"
        schedule_days = list(WEEKEND)
    elif re.search(r"\b(?:weekly|every\s+week)\b", low):
        schedule_type = "weekly"
        schedule_days = ["mon", "wed", "fri"]

    # Budget
    budget_cap = default_budget
    m_bud = re.search(r"(?:under|below|within|max|₹|rs\.?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})", low)
    if m_bud:
        val = int(m_bud.group(1))
        if 50 <= val <= 50000:
            budget_cap = val

    # Cuisine
    cuisine: str | None = None
    for alias, canon in _CUISINE_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", low):
            cuisine = canon
            break

    # Diners
    diners = 1
    m_din = re.search(r"\bfor\s+([2-6])\b", low)
    if m_din:
        diners = int(m_din.group(1))

    slot_label = meal_slot.replace("_", " ").title()
    sched_label = schedule_type.title()
    title = f"{sched_label} {slot_label} under ₹{budget_cap}"
    if cuisine:
        title = f"{sched_label} {cuisine} {slot_label} (₹{budget_cap})"

    return {
        "title": title[:140],
        "schedule_type": schedule_type,
        "schedule_days": schedule_days,
        "meal_slot": meal_slot,
        "budget_cap": budget_cap,
        "cuisine": cuisine,
        "diners_count": diners,
    }


def _serialize_plan(plan: SavedMealPlan) -> dict[str, Any]:
    return {
        "id": plan.id,
        "title": plan.title,
        "schedule_type": plan.schedule_type,
        "schedule_days": list(plan.schedule_days or []),
        "meal_slot": plan.meal_slot,
        "prompt_text": plan.prompt_text,
        "budget_cap": plan.budget_cap,
        "cuisine": plan.cuisine,
        "diners_count": plan.diners_count,
        "reminder_opt_in": bool(plan.reminder_opt_in),
        "is_active": bool(plan.is_active),
        "auto_order_enabled": False,  # Hard invariant — never true
        "last_suggested_at": plan.last_suggested_at.isoformat() if plan.last_suggested_at else None,
        "created_at": plan.created_at.isoformat(),
    }


def create_saved_meal_plan_service(
    db: Session,
    user: User,
    *,
    prompt_text: str | None = None,
    title: str | None = None,
    schedule_type: str | None = None,
    schedule_days: list[str] | None = None,
    meal_slot: str | None = None,
    budget_cap: int | None = None,
    cuisine: str | None = None,
    diners_count: int | None = None,
    reminder_opt_in: bool = False,
) -> dict[str, Any]:
    parsed = parse_autopilot_prompt(prompt_text or "", default_budget=user.profile.default_budget)
    now = utcnow()
    plan = SavedMealPlan(
        id=f"auto_{secrets.token_hex(6)}",
        user_id=user.id,
        title=(title.strip() if title and title.strip() else parsed["title"])[:140],
        schedule_type=(schedule_type or parsed["schedule_type"])[:32],
        schedule_days=list(schedule_days) if schedule_days is not None else parsed["schedule_days"],
        meal_slot=(meal_slot or parsed["meal_slot"])[:24],
        prompt_text=(prompt_text or "").strip()[:300],
        budget_cap=max(50, min(int(budget_cap or parsed["budget_cap"]), 100000)),
        cuisine=cuisine if cuisine is not None else parsed["cuisine"],
        diners_count=max(1, min(int(diners_count or parsed["diners_count"]), 8)),
        reminder_opt_in=bool(reminder_opt_in),
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(plan)
    db.commit()
    return {
        "ok": True,
        "plan": _serialize_plan(plan),
        "background_notifications_available": False,
        "scheduler_notice": AUTOPILOT_SCHEDULER_NOTICE,
        "safety_notice": AUTOPILOT_SAFETY_NOTICE,
    }


def list_autopilot_plans_service(db: Session, user: User, *, now_utc: datetime | None = None) -> dict[str, Any]:
    rows = db.scalars(
        select(SavedMealPlan)
        .where(SavedMealPlan.user_id == user.id)
        .order_by(SavedMealPlan.is_active.desc(), SavedMealPlan.updated_at.desc())
        .limit(12)
    ).all()
    ctx = get_contextual_meal_period(now_utc)
    prefs = compute_user_preferences(db, user, now_utc=now_utc)
    return {
        "ok": True,
        "plans": [_serialize_plan(r) for r in rows],
        "current_meal_context": ctx,
        "favourite_rotation": (prefs.get("reorder_suggestions") or [])[:3],
        "background_notifications_available": False,
        "scheduler_notice": AUTOPILOT_SCHEDULER_NOTICE,
        "safety_notice": AUTOPILOT_SAFETY_NOTICE,
    }


def delete_saved_meal_plan_service(db: Session, user: User, plan_id: str) -> dict[str, Any]:
    plan = db.scalar(
        select(SavedMealPlan).where(SavedMealPlan.id == plan_id.strip(), SavedMealPlan.user_id == user.id)
    )
    if plan is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Saved meal plan not found."}
    db.delete(plan)
    db.commit()
    return {"ok": True, "deleted_id": plan_id}


def run_autopilot_suggestion_service(
    db: Session,
    user: User,
    plan_id: str,
    *,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Generate fresh, strictly safe meal recommendations for a saved Autopilot plan.

    NEVER mutates cart or places any order — returns proposals for explicit user selection.
    """
    plan = db.scalar(
        select(SavedMealPlan).where(SavedMealPlan.id == plan_id.strip(), SavedMealPlan.user_id == user.id)
    )
    if plan is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Saved meal plan not found."}

    result = optimize_meal_plans_service(
        db,
        user,
        mode="best_value",
        budget=plan.budget_cap,
        diners_count=plan.diners_count,
        cuisine=plan.cuisine,
        now_utc=now_utc,
    )
    plan.last_suggested_at = utcnow()
    db.commit()

    return {
        "ok": True,
        "saved_plan": _serialize_plan(plan),
        "recommendations": result,
        "auto_ordered": False,
        "requires_explicit_user_selection": True,
        "safety_notice": AUTOPILOT_SAFETY_NOTICE,
    }
