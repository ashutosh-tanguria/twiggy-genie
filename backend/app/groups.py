"""Group Dining — Official Bonus (safe, transactional, single-restaurant, privacy-preserving).

Security & privacy invariants:
- Single restaurant per group session.
- Private dietary & allergen profiles are NEVER exposed to other group participants.
- Individual items are validated against that participant's own SafeCart policy + host budget cap.
- Shared items are validated against the STRICTEST intersection of diets and union of allergens
  across ALL group members (without revealing which participant holds which restriction).
- Expiring, revocable invite codes prevent unauthorized joins.
- Only the host may preview and place the final order via ConfirmLock (including 2-step >₹2,000 ack).
- Any membership change, item change, or budget change increments `session.version` and invalidates
  any pending host preview.
- Clearly labelled simulated commerce; no real split payments.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.config import get_settings
from backend.app.db import is_postgres
from backend.app.models import (
    Cart,
    Confirmation,
    Dish,
    GroupCartItem,
    GroupMember,
    GroupSession,
    Order,
    OrderItem,
    Profile,
    Restaurant,
    User,
    utcnow,
)
from backend.app.policies import (
    ALLERGEN_DISCLAIMER,
    EffectivePolicy,
    check_dish_safety,
    check_restaurant_available,
    compute_eta_minutes,
    diet_to_rules,
    rules_to_diet_label,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _load_group(db: Session, session_id: str, *, lock: bool = False) -> GroupSession | None:
    stmt = (
        select(GroupSession)
        .options(
            selectinload(GroupSession.members),
            selectinload(GroupSession.items).selectinload(GroupCartItem.dish),
            selectinload(GroupSession.restaurant),
        )
        .where(GroupSession.id == session_id.strip())
        .execution_options(populate_existing=True)
    )
    if lock and is_postgres(db):
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def _invalidate_group_preview(db: Session, grp: GroupSession, now: datetime) -> None:
    if grp.pending_confirmation_id:
        conf = db.get(Confirmation, grp.pending_confirmation_id)
        if conf is not None and conf.consumed_at is None and conf.invalidated_at is None:
            conf.invalidated_at = now
        grp.pending_confirmation_id = None


def _compute_group_shared_policy(db: Session, grp: GroupSession) -> EffectivePolicy:
    """Intersect diets and union allergens across ALL group members without exposing private details."""
    member_ids = [m.user_id for m in grp.members]
    profiles = db.scalars(select(Profile).where(Profile.user_id.in_(member_ids))).all() if member_ids else []
    allowed_veg: set[str] = {"veg", "egg", "nonveg"}
    jain_req = False
    excluded: set[str] = set()
    for p in profiles:
        p_veg, p_jain = diet_to_rules(p.diet)
        allowed_veg &= p_veg
        jain_req = jain_req or p_jain
        excluded.update(p.allergens or [])
    if not allowed_veg:
        allowed_veg = {"veg"}
    return EffectivePolicy(
        city=grp.city,
        allowed_veg_types=allowed_veg,
        jain_required=jain_req,
        excluded_allergens=excluded,
        effective_budget=grp.budget_cap,
        profile_budget=grp.budget_cap,
        max_eta_minutes=None,
        diet_label=rules_to_diet_label(allowed_veg, jain_req),
    )


def _member_individual_policy(profile: Profile, budget_cap: int) -> EffectivePolicy:
    p_veg, p_jain = diet_to_rules(profile.diet)
    return EffectivePolicy(
        city=profile.city,
        allowed_veg_types=p_veg,
        jain_required=p_jain,
        excluded_allergens=set(profile.allergens or []),
        effective_budget=budget_cap,
        profile_budget=budget_cap,
        max_eta_minutes=None,
        diet_label=rules_to_diet_label(p_veg, p_jain),
    )


def format_group_view(db: Session, grp: GroupSession, viewer: User) -> dict[str, Any]:
    """Build privacy-safe group view — never exposes any member's private allergies or diet."""
    now = utcnow()
    is_host = grp.host_user_id == viewer.id
    member_map = {m.user_id: m.display_name for m in grp.members}
    subtotals: dict[str, int] = {m.user_id: 0 for m in grp.members}
    shared_subtotal = 0
    total = 0
    max_prep = 0
    items_out: list[dict[str, Any]] = []

    for it in grp.items:
        if it.dish is None:
            continue
        lt = int(it.dish.price) * int(it.quantity)
        total += lt
        max_prep = max(max_prep, int(it.dish.prep_minutes))
        if it.is_shared:
            shared_subtotal += lt
        else:
            subtotals[it.added_by_user_id] = subtotals.get(it.added_by_user_id, 0) + lt
        items_out.append(
            {
                "item_id": it.id,
                "dish_id": it.dish.id,
                "name": it.dish.name,
                "unit_price": it.dish.price,
                "quantity": it.quantity,
                "line_total": lt,
                "is_shared": it.is_shared,
                "added_by": member_map.get(it.added_by_user_id, "Member"),
                "can_remove": is_host or it.added_by_user_id == viewer.id,
                "veg_type": it.dish.veg_type,
                "jain_friendly": it.dish.jain_friendly,
            }
        )

    eta_minutes: int | None = None
    if grp.restaurant is not None and items_out:
        host_profile = db.get(Profile, grp.host_user_id)
        if host_profile is not None:
            _, _, eta_minutes = compute_eta_minutes(host_profile, grp.restaurant, max_prep)

    invite_active = bool(
        grp.invite_code
        and grp.invite_expires_at is not None
        and _ensure_utc(grp.invite_expires_at) > now
        and grp.status == "OPEN"
    )

    member_count = max(1, len(grp.members))
    shared_per_person = round(shared_subtotal / member_count) if shared_subtotal else 0

    return {
        "ok": True,
        "session_id": grp.id,
        "title": grp.title,
        "city": grp.city,
        "status": grp.status,
        "version": grp.version,
        "is_host": is_host,
        "budget_cap": grp.budget_cap,
        "restaurant": (
            {
                "restaurant_id": grp.restaurant.id,
                "name": grp.restaurant.name,
                "cuisine": grp.restaurant.cuisine,
                "is_open": grp.restaurant.is_open,
            }
            if grp.restaurant
            else None
        ),
        "invite_code": grp.invite_code if (is_host and invite_active) else None,
        "invite_expires_at": _ensure_utc(grp.invite_expires_at).isoformat() if (is_host and invite_active and grp.invite_expires_at) else None,
        "members": [
            {
                "display_name": m.display_name,
                "role": m.role,
                "is_you": m.user_id == viewer.id,
                "individual_subtotal": subtotals.get(m.user_id, 0),
                "estimated_share_with_shared": subtotals.get(m.user_id, 0) + shared_per_person,
            }
            for m in grp.members
        ],
        "items": items_out,
        "item_count": sum(i["quantity"] for i in items_out),
        "shared_subtotal": shared_subtotal,
        "total_amount": total,
        "budget_remaining": max(0, grp.budget_cap - total),
        "eta_minutes": eta_minutes,
        "requires_high_value_ack": total > get_settings().high_value_threshold_inr,
        "pending_confirmation_id": grp.pending_confirmation_id if is_host else None,
        "order_id": grp.order_id,
        "privacy_note": "Individual dietary & allergen profiles remain private; shared dishes automatically satisfy all members' safety rules.",
        "simulation_note": "Simulated group dining order — no real split payments or external delivery partners.",
    }


def create_group_session_service(
    db: Session,
    host: User,
    *,
    title: str = "Group Dining",
    budget_cap: int = 2000,
    restaurant_id: str | None = None,
    invite_ttl_minutes: int = 60,
) -> dict[str, Any]:
    now = utcnow()
    rest: Restaurant | None = None
    if restaurant_id:
        rest = db.get(Restaurant, restaurant_id.strip())
        if rest is None:
            return {"ok": False, "code": "NOT_FOUND", "message": f"Restaurant '{restaurant_id}' not found."}
        avail_err = check_restaurant_available(rest, host.profile.city, now)
        if avail_err is not None:
            return avail_err

    sid = f"grp_{secrets.token_hex(6)}"
    code = f"JOIN-{secrets.token_urlsafe(6).upper()}"
    grp = GroupSession(
        id=sid,
        host_user_id=host.id,
        title=(title or "Group Dining").strip()[:120],
        city=host.profile.city,
        restaurant_id=rest.id if rest else None,
        budget_cap=max(100, min(int(budget_cap), 100000)),
        invite_code=code,
        invite_expires_at=now + timedelta(minutes=max(5, min(invite_ttl_minutes, 1440))),
        status="OPEN",
        version=1,
        created_at=now,
        updated_at=now,
    )
    db.add(grp)
    db.flush()
    db.add(
        GroupMember(
            session_id=grp.id,
            user_id=host.id,
            display_name=host.name,
            role="host",
            joined_at=now,
        )
    )
    db.commit()
    loaded = _load_group(db, grp.id)
    assert loaded is not None
    return format_group_view(db, loaded, host)


def list_user_groups_service(db: Session, user: User) -> dict[str, Any]:
    sids = db.scalars(select(GroupMember.session_id).where(GroupMember.user_id == user.id)).all()
    if not sids:
        return {"ok": True, "groups": []}
    rows = db.scalars(
        select(GroupSession)
        .options(
            selectinload(GroupSession.members),
            selectinload(GroupSession.items).selectinload(GroupCartItem.dish),
            selectinload(GroupSession.restaurant),
        )
        .where(GroupSession.id.in_(sids))
        .order_by(GroupSession.updated_at.desc())
        .limit(15)
    ).all()
    return {"ok": True, "groups": [format_group_view(db, g, user) for g in rows]}


def get_group_session_service(db: Session, user: User, session_id: str) -> dict[str, Any]:
    grp = _load_group(db, session_id)
    if grp is None or not any(m.user_id == user.id for m in grp.members):
        return {"ok": False, "code": "NOT_FOUND", "message": "Group session not found or access denied."}
    return format_group_view(db, grp, user)


def join_group_by_invite_service(db: Session, user: User, invite_code: str) -> dict[str, Any]:
    now = utcnow()
    code = invite_code.strip()
    stmt = (
        select(GroupSession)
        .options(
            selectinload(GroupSession.members),
            selectinload(GroupSession.items).selectinload(GroupCartItem.dish),
            selectinload(GroupSession.restaurant),
        )
        .where(GroupSession.invite_code == code)
    )
    if is_postgres(db):
        stmt = stmt.with_for_update()
    grp = db.scalar(stmt)
    if grp is None or grp.status != "OPEN":
        return {"ok": False, "code": "INVITE_INVALID", "message": "Invalid or revoked group invitation code."}
    if grp.invite_expires_at is None or _ensure_utc(grp.invite_expires_at) <= now:
        return {"ok": False, "code": "INVITE_EXPIRED", "message": "This group invitation link has expired."}
    if user.profile.city.lower() != grp.city.lower():
        return {
            "ok": False,
            "code": "CITY_MISMATCH",
            "message": f"This group session is in {grp.city}, but your profile city is {user.profile.city}.",
        }
    if not any(m.user_id == user.id for m in grp.members):
        db.add(
            GroupMember(
                session_id=grp.id,
                user_id=user.id,
                display_name=user.name,
                role="member",
                joined_at=now,
            )
        )
        grp.version += 1
        grp.updated_at = now
        _invalidate_group_preview(db, grp, now)
        db.commit()
    loaded = _load_group(db, grp.id)
    assert loaded is not None
    return format_group_view(db, loaded, user)


def revoke_group_invite_service(db: Session, host: User, session_id: str) -> dict[str, Any]:
    now = utcnow()
    grp = _load_group(db, session_id, lock=True)
    if grp is None or grp.host_user_id != host.id:
        return {"ok": False, "code": "FORBIDDEN", "message": "Only the group host can revoke invitations."}
    grp.invite_code = None
    grp.invite_expires_at = None
    grp.updated_at = now
    db.commit()
    loaded = _load_group(db, grp.id)
    assert loaded is not None
    return format_group_view(db, loaded, host)


def remove_group_member_service(
    db: Session,
    host: User,
    session_id: str,
    target_display_name_or_user_id: str,
) -> dict[str, Any]:
    """Host-only removal of a participant; removes their individual items, bumps version, invalidates preview."""
    now = utcnow()
    grp = _load_group(db, session_id, lock=True)
    if grp is None or grp.host_user_id != host.id:
        return {"ok": False, "code": "FORBIDDEN", "message": "Only the group host can remove participants."}
    if grp.status != "OPEN":
        return {"ok": False, "code": "GROUP_CLOSED", "message": "Group session is closed."}

    needle = target_display_name_or_user_id.strip()
    target = next(
        (m for m in grp.members if m.user_id == needle or m.display_name.lower() == needle.lower()),
        None,
    )
    if target is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Group participant not found."}
    if target.user_id == grp.host_user_id:
        return {"ok": False, "code": "FORBIDDEN", "message": "The group host cannot be removed."}

    # Remove individual items added by the removed participant
    remaining_items = 0
    for it in list(grp.items):
        if it.added_by_user_id == target.user_id and not it.is_shared:
            db.delete(it)
        else:
            remaining_items += 1
    db.delete(target)
    db.flush()
    if remaining_items == 0:
        grp.restaurant_id = None
    grp.version += 1
    grp.updated_at = now
    _invalidate_group_preview(db, grp, now)
    db.commit()
    loaded = _load_group(db, grp.id)
    assert loaded is not None
    return format_group_view(db, loaded, host)


def update_group_budget_service(
    db: Session,
    host: User,
    session_id: str,
    budget_cap: int,
) -> dict[str, Any]:
    """Host-only budget update; bumps version and invalidates any stale preview."""
    now = utcnow()
    grp = _load_group(db, session_id, lock=True)
    if grp is None or grp.host_user_id != host.id:
        return {"ok": False, "code": "FORBIDDEN", "message": "Only the group host can update group budget."}
    if grp.status != "OPEN":
        return {"ok": False, "code": "GROUP_CLOSED", "message": "Group session is closed."}
    grp.budget_cap = max(100, min(int(budget_cap), 100000))
    grp.version += 1
    grp.updated_at = now
    _invalidate_group_preview(db, grp, now)
    db.commit()
    loaded = _load_group(db, grp.id)
    assert loaded is not None
    return format_group_view(db, loaded, host)


def add_group_item_service(
    db: Session,
    user: User,
    session_id: str,
    *,
    dish_id: str,
    quantity: int = 1,
    is_shared: bool = False,
) -> dict[str, Any]:
    now = utcnow()
    settings = get_settings()
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0 or quantity > settings.max_item_quantity:
        return {"ok": False, "code": "INVALID_QUANTITY", "message": f"Quantity must be between 1 and {settings.max_item_quantity}."}

    grp = _load_group(db, session_id, lock=True)
    if grp is None or not any(m.user_id == user.id for m in grp.members):
        return {"ok": False, "code": "FORBIDDEN", "message": "You are not a member of this group session."}
    if grp.status != "OPEN":
        return {"ok": False, "code": "GROUP_CLOSED", "message": "This group session is no longer accepting items."}

    dish = db.scalar(select(Dish).options(selectinload(Dish.restaurant)).where(Dish.id == dish_id.strip()))
    if dish is None or dish.restaurant is None:
        return {"ok": False, "code": "NOT_FOUND", "message": f"Dish '{dish_id}' not found."}

    avail_err = check_restaurant_available(dish.restaurant, grp.city, now)
    if avail_err is not None:
        return avail_err

    if grp.restaurant_id is not None and grp.items and grp.restaurant_id != dish.restaurant_id:
        r_name = grp.restaurant.name if grp.restaurant else grp.restaurant_id
        return {
            "ok": False,
            "code": "CART_RESTAURANT_CONFLICT",
            "message": f"This group session is locked to {r_name}. All items in a group must come from one restaurant.",
        }

    # Validate dish safety: shared -> strictest ALL members (privacy-preserving message!); individual -> caller's profile
    if is_shared:
        shared_policy = _compute_group_shared_policy(db, grp)
        safety_err = check_dish_safety(dish, shared_policy)
        if safety_err is not None:
            return {
                "ok": False,
                "code": safety_err["code"],
                "message": (
                    f"{dish.name} cannot be added as a shared dish because it conflicts with a group member's "
                    "private dietary or allergen restriction."
                ),
                "details": {"is_shared": True, "dish_id": dish.id},
                "retryable": False,
            }
    else:
        indiv_policy = _member_individual_policy(user.profile, grp.budget_cap)
        safety_err = check_dish_safety(dish, indiv_policy)
        if safety_err is not None:
            return safety_err

    current_total = sum(int(ci.dish.price) * int(ci.quantity) for ci in grp.items if ci.dish is not None)
    new_total = current_total + int(dish.price) * quantity
    if new_total > grp.budget_cap:
        return {
            "ok": False,
            "code": "BUDGET_EXCEEDED",
            "message": f"Adding {quantity}× {dish.name} brings group total to ₹{new_total}, exceeding the host budget cap of ₹{grp.budget_cap}.",
            "details": {"proposed_total": new_total, "budget_cap": grp.budget_cap},
            "retryable": False,
        }

    grp.restaurant_id = dish.restaurant_id
    db.add(
        GroupCartItem(
            session_id=grp.id,
            added_by_user_id=user.id,
            dish_id=dish.id,
            quantity=quantity,
            is_shared=bool(is_shared),
            created_at=now,
        )
    )
    grp.version += 1
    grp.updated_at = now
    _invalidate_group_preview(db, grp, now)
    db.commit()
    loaded = _load_group(db, grp.id)
    assert loaded is not None
    return format_group_view(db, loaded, user)


def remove_group_item_service(db: Session, user: User, session_id: str, item_id: int) -> dict[str, Any]:
    now = utcnow()
    grp = _load_group(db, session_id, lock=True)
    if grp is None or not any(m.user_id == user.id for m in grp.members):
        return {"ok": False, "code": "FORBIDDEN", "message": "Access denied."}
    if grp.status != "OPEN":
        return {"ok": False, "code": "GROUP_CLOSED", "message": "Group session is closed."}

    target = next((it for it in grp.items if it.id == item_id), None)
    if target is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Group cart item not found."}
    if grp.host_user_id != user.id and target.added_by_user_id != user.id:
        return {"ok": False, "code": "FORBIDDEN", "message": "Only the host or item owner can remove this item."}

    db.delete(target)
    db.flush()
    if len([it for it in grp.items if it.id != item_id]) == 0:
        grp.restaurant_id = None
    grp.version += 1
    grp.updated_at = now
    _invalidate_group_preview(db, grp, now)
    db.commit()
    loaded = _load_group(db, grp.id)
    assert loaded is not None
    return format_group_view(db, loaded, user)


def preview_group_order_service(db: Session, host: User, session_id: str) -> dict[str, Any]:
    """Host-only ConfirmLock preview of the group cart with full member/shared revalidation."""
    now = utcnow()
    settings = get_settings()
    grp = _load_group(db, session_id, lock=True)
    if grp is None or grp.host_user_id != host.id:
        return {"ok": False, "code": "FORBIDDEN", "message": "Only the group host may preview and checkout."}
    if grp.status != "OPEN":
        return {"ok": False, "code": "GROUP_CLOSED", "message": "This group session is already closed or ordered."}
    if not grp.items or grp.restaurant is None:
        return {"ok": False, "code": "EMPTY_CART", "message": "Group cart is empty."}

    avail_err = check_restaurant_available(grp.restaurant, grp.city, now)
    if avail_err is not None:
        return avail_err

    # Revalidate every item against current member/shared policies
    shared_policy = _compute_group_shared_policy(db, grp)
    profiles_by_uid = {
        p.user_id: p
        for p in db.scalars(select(Profile).where(Profile.user_id.in_([m.user_id for m in grp.members]))).all()
    }
    total = 0
    max_prep = 0
    merged: dict[str, dict[str, Any]] = {}
    for it in grp.items:
        dish = it.dish
        if dish is None:
            continue
        if it.is_shared:
            err = check_dish_safety(dish, shared_policy)
            if err is not None:
                return {
                    "ok": False,
                    "code": err["code"],
                    "message": f"Shared dish {dish.name} conflicts with current group member safety rules.",
                }
        else:
            p = profiles_by_uid.get(it.added_by_user_id)
            if p is not None:
                err = check_dish_safety(dish, _member_individual_policy(p, grp.budget_cap))
                if err is not None:
                    return err
        lt = int(dish.price) * int(it.quantity)
        total += lt
        max_prep = max(max_prep, int(dish.prep_minutes))
        if dish.id in merged:
            merged[dish.id]["quantity"] += int(it.quantity)
            merged[dish.id]["line_total"] += lt
        else:
            merged[dish.id] = {
                "dish_id": dish.id,
                "name": dish.name,
                "unit_price": int(dish.price),
                "quantity": int(it.quantity),
                "line_total": lt,
            }

    if total > grp.budget_cap:
        return {
            "ok": False,
            "code": "BUDGET_EXCEEDED",
            "message": f"Group total ₹{total} exceeds host budget cap ₹{grp.budget_cap}.",
        }

    dist_km, _, eta_minutes = compute_eta_minutes(host.profile, grp.restaurant, max_prep)
    items_sorted = sorted(merged.values(), key=lambda x: x["dish_id"])
    snapshot = {
        "group_session_id": grp.id,
        "group_version": grp.version,
        "user_id": host.id,
        "restaurant_id": grp.restaurant.id,
        "restaurant_name": grp.restaurant.name,
        "city": grp.city,
        "delivery_address": host.profile.address,
        "member_count": len(grp.members),
        "items": items_sorted,
        "total_amount": total,
        "eta_minutes": eta_minutes,
        "distance_km": dist_km,
    }
    snap_hash = hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

    # Bind confirmation to host's cart row (FK requirement) with group snapshot metadata
    host_cart = db.scalar(select(Cart).where(Cart.user_id == host.id))
    if host_cart is None:
        host_cart = Cart(user_id=host.id, version=1, restrictions={})
        db.add(host_cart)
        db.flush()

    _invalidate_group_preview(db, grp, now)
    cid = f"conf_grp_{secrets.token_urlsafe(20)}"
    requires_hv = total > settings.high_value_threshold_inr
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)

    conf = Confirmation(
        id=cid,
        user_id=host.id,
        cart_id=host_cart.id,
        cart_version=grp.version,
        profile_version=host.profile.version,
        snapshot_hash=snap_hash,
        snapshot_json=snapshot,
        total_amount=total,
        requires_high_value_ack=requires_hv,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(conf)
    grp.pending_confirmation_id = cid
    db.commit()

    return {
        "ok": True,
        "confirmation_id": cid,
        "expires_at": expires_at.isoformat(),
        "requires_high_value_ack": requires_hv,
        "preview": snapshot,
        "allergen_note": ALLERGEN_DISCLAIMER,
    }


def approve_group_order_service(
    db: Session,
    host: User,
    session_id: str,
    confirmation_id: str,
    *,
    confirm_high_value_step: bool = False,
) -> dict[str, Any]:
    """Host-only atomic ConfirmLock order placement for a group dining session (with 2-step >₹2,000 ack)."""
    now = utcnow()
    settings = get_settings()
    grp = _load_group(db, session_id, lock=True)
    if grp is None or grp.host_user_id != host.id:
        db.rollback()
        return {"ok": False, "code": "FORBIDDEN", "message": "Only the group host may place the group order."}

    conf_stmt = select(Confirmation).where(
        Confirmation.id == confirmation_id.strip(),
        Confirmation.user_id == host.id,
    )
    if is_postgres(db):
        conf_stmt = conf_stmt.with_for_update()
    conf = db.scalar(conf_stmt)
    if conf is None:
        db.rollback()
        return {"ok": False, "code": "CONFIRMATION_STALE", "message": "Group preview is stale or invalid. Please generate a fresh preview."}

    # Idempotent replay if confirmation was already consumed into a group order (prevents duplicate checkout!)
    if conf.consumed_at is not None and conf.order_id:
        existing_order = db.scalar(
            select(Order).options(selectinload(Order.items)).where(Order.id == conf.order_id, Order.user_id == host.id)
        )
        if existing_order is not None:
            from backend.app.commerce import format_order_response

            resp = {"ok": True, "idempotent_replay": True, "order": format_order_response(existing_order, now)}
            db.rollback()
            return resp

    if grp.status != "OPEN" or grp.pending_confirmation_id != conf.id:
        db.rollback()
        return {"ok": False, "code": "CONFIRMATION_STALE", "message": "Group preview is stale or session is already closed."}
    if (
        conf.invalidated_at is not None
        or conf.cart_version != grp.version
        or conf.profile_version != host.profile.version
    ):
        db.rollback()
        return {"ok": False, "code": "CONFIRMATION_STALE", "message": "Group members, items, or host profile changed after preview. Please preview again."}
    if now >= _ensure_utc(conf.expires_at):
        conf.invalidated_at = now
        grp.pending_confirmation_id = None
        db.commit()
        return {"ok": False, "code": "CONFIRMATION_EXPIRED", "message": "Group preview expired after 5 minutes."}

    # Revalidate live restaurant availability & all current member/shared policies at placement time
    if grp.restaurant is None:
        return {"ok": False, "code": "EMPTY_CART", "message": "Group cart has no restaurant."}
    avail_err = check_restaurant_available(grp.restaurant, grp.city, now)
    if avail_err is not None:
        conf.invalidated_at = now
        grp.pending_confirmation_id = None
        db.commit()
        return avail_err

    shared_policy = _compute_group_shared_policy(db, grp)
    profiles_by_uid = {
        p.user_id: p
        for p in db.scalars(select(Profile).where(Profile.user_id.in_([m.user_id for m in grp.members]))).all()
    }
    live_total = 0
    for it in grp.items:
        dish = it.dish
        if dish is None:
            continue
        if it.is_shared:
            err = check_dish_safety(dish, shared_policy)
            if err is not None:
                conf.invalidated_at = now
                grp.pending_confirmation_id = None
                db.commit()
                return {
                    "ok": False,
                    "code": err["code"],
                    "message": f"Shared dish {dish.name} no longer satisfies all group members' safety rules. Please review.",
                }
        else:
            p = profiles_by_uid.get(it.added_by_user_id)
            if p is not None:
                err = check_dish_safety(dish, _member_individual_policy(p, grp.budget_cap))
                if err is not None:
                    conf.invalidated_at = now
                    grp.pending_confirmation_id = None
                    db.commit()
                    return err
        live_total += int(dish.price) * int(it.quantity)

    if live_total != conf.total_amount or live_total > grp.budget_cap:
        conf.invalidated_at = now
        grp.pending_confirmation_id = None
        db.commit()
        return {
            "ok": False,
            "code": "CONFIRMATION_STALE",
            "message": "Group total changed since preview or exceeds budget cap. Please generate a fresh preview.",
        }

    if conf.requires_high_value_ack:
        if conf.high_value_first_confirmed_at is None:
            conf.high_value_first_confirmed_at = now
            db.commit()
            return {
                "ok": False,
                "code": "HIGH_VALUE_SECOND_CONFIRM_REQUIRED",
                "requires_second_confirmation": True,
                "confirmation_id": conf.id,
                "total_amount": conf.total_amount,
                "message": f"Group order totals ₹{conf.total_amount} (> ₹{settings.high_value_threshold_inr}). Click Confirm High-Value Order to finalize.",
            }
        if not confirm_high_value_step:
            cid_copy = conf.id
            total_copy = conf.total_amount
            db.rollback()
            return {
                "ok": False,
                "code": "HIGH_VALUE_SECOND_CONFIRM_REQUIRED",
                "requires_second_confirmation": True,
                "confirmation_id": cid_copy,
                "total_amount": total_copy,
                "message": f"Explicit second high-value confirmation required for group order ₹{total_copy} (> ₹{settings.high_value_threshold_inr}).",
            }

    snap = conf.snapshot_json
    order_id = f"ORD-{secrets.token_hex(4).upper()}"
    receipt = {
        "verified_at": now.isoformat(),
        "order_type": "group_dining",
        "group_session_id": grp.id,
        "member_count": len(grp.members),
        "user_profile_check": {"passed": True, "city": grp.city, "host_profile_version": host.profile.version},
        "dietary_check": {"passed": True, "mode": "individual_and_strictest_shared_verified"},
        "allergen_check": {"passed": True, "privacy_preserved": True, "disclaimer": ALLERGEN_DISCLAIMER},
        "budget_check": {"passed": True, "server_total_inr": int(snap["total_amount"]), "effective_budget_inr": grp.budget_cap},
        "availability_check": {"passed": True, "restaurant_id": snap["restaurant_id"], "restaurant_name": snap["restaurant_name"], "is_open": True},
        "cart_snapshot_check": {"passed": True, "group_version": grp.version, "snapshot_hash_prefix": conf.snapshot_hash[:12]},
        "confirmation_check": {"passed": True, "confirmation_id_prefix": conf.id[:16], "single_use_consumed": True},
        "high_value_check": {"required": conf.requires_high_value_ack, "threshold_inr": settings.high_value_threshold_inr, "acknowledged": conf.requires_high_value_ack},
        "transaction_check": {"passed": True, "order_id": order_id, "atomic_commit": True},
    }

    order = Order(
        id=order_id,
        user_id=host.id,
        confirmation_id=conf.id,
        restaurant_id=str(snap["restaurant_id"]),
        restaurant_name=str(snap["restaurant_name"]),
        total_amount=int(snap["total_amount"]),
        delivery_address=str(snap["delivery_address"]),
        eta_minutes=int(snap["eta_minutes"]),
        status="PLACED",
        placed_at=now,
        simulation_duration_seconds=settings.simulation_duration_seconds,
        decision_receipt_json=receipt,
    )
    db.add(order)
    db.flush()
    for it in snap["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=it["dish_id"],
                dish_name=it["name"],
                unit_price=int(it["unit_price"]),
                quantity=int(it["quantity"]),
                line_total=int(it["line_total"]),
            )
        )
    conf.consumed_at = now
    conf.order_id = order.id
    grp.status = "ORDERED"
    grp.order_id = order.id
    grp.invite_code = None
    grp.pending_confirmation_id = None
    grp.updated_at = now

    from backend.app.commerce import format_order_response

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.confirmation_id == conf.id, Order.user_id == host.id)
        )
        if existing is not None:
            return {"ok": True, "idempotent_replay": True, "order": format_order_response(existing, now)}
        raise

    created = db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order_id))
    assert created is not None
    return {"ok": True, "order": format_order_response(created, now)}
