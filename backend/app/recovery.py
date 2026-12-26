"""Genie Rescue — unified execution reconciliation & PostgreSQL idempotency engine.

Implements:
1. Durable per-user PostgreSQL request-level `Idempotency-Key` records protecting all state-changing
   mutations against retries, double-clicks, network interruptions, and payload conflicts.
2. Lightweight deterministic recovery state machine:
   DETECTED -> RECONCILED -> (RECOVERABLE | BLOCKED) -> USER_REVIEW -> COMPLETED
3. Authoritative PostgreSQL reconciliation across browser refreshes, restarts, provider timeouts,
   restaurant availability shifts, price drift, invalidated confirmations, and group version changes.

Hard safety invariants:
- Never trusts an LLM's claim that an operation completed; always reads authoritative PostgreSQL state.
- Never blindly retries state-changing mutations.
- Never falsely marks a failed or uncertain order as completed.
- Always requires renewed explicit authorization for any changed checkout snapshot.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.models import (
    Cart,
    CartItem,
    Confirmation,
    Conversation,
    GroupMember,
    GroupSession,
    IdempotencyRecord,
    Order,
    RecoveryEvent,
    User,
    utcnow,
)
from backend.app.observability import metrics
from backend.app.policies import check_dish_safety, check_restaurant_available, compute_effective_policy

RECOVERY_STATES = ("DETECTED", "RECONCILED", "RECOVERABLE", "BLOCKED", "USER_REVIEW", "COMPLETED")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compute_request_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def lookup_idempotency_record(
    db: Session,
    user_id: str,
    endpoint: str,
    idempotency_key: str | None,
    payload: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None]:
    """Check if this user + endpoint + idempotency_key was already processed."""
    if not idempotency_key or not idempotency_key.strip():
        return None, None
    clean_key = idempotency_key.strip()[:96]
    rec_id = f"{user_id}:{endpoint}:{clean_key}"
    req_hash = compute_request_hash(payload)
    now = utcnow()

    existing = db.get(IdempotencyRecord, rec_id)
    if existing is None:
        return rec_id, None

    if _ensure_utc(existing.expires_at) <= now:
        db.delete(existing)
        db.commit()
        return rec_id, None

    if existing.request_hash != req_hash:
        return rec_id, {
            "ok": False,
            "code": "IDEMPOTENCY_KEY_CONFLICT",
            "message": "This Idempotency-Key was already used with a different request payload.",
            "details": {"endpoint": endpoint},
            "retryable": False,
        }

    replayed = dict(existing.response_json or {})
    replayed["idempotent_replay"] = True
    metrics.inc("idempotent_replays_total")
    return rec_id, replayed


def store_idempotency_record(
    db: Session,
    *,
    record_id: str | None,
    user_id: str,
    endpoint: str,
    payload: dict[str, Any],
    response: dict[str, Any],
    ttl_seconds: int = 3600,
) -> None:
    if not record_id:
        return
    now = utcnow()
    rec = IdempotencyRecord(
        id=record_id,
        user_id=user_id,
        endpoint=endpoint,
        request_hash=compute_request_hash(payload),
        response_json=response,
        created_at=now,
        expires_at=now + timedelta(seconds=max(60, ttl_seconds)),
    )
    try:
        db.add(rec)
        db.commit()
    except IntegrityError:
        db.rollback()


def prune_expired_idempotency_records(db: Session) -> int:
    now = utcnow()
    res = db.execute(delete(IdempotencyRecord).where(IdempotencyRecord.expires_at <= now))
    db.commit()
    return int(res.rowcount or 0)


def record_recovery_event(
    db: Session,
    *,
    user_id: str,
    event_type: str,
    state: str,
    conversation_id: str | None = None,
    idempotency_key: str | None = None,
    details: dict[str, Any] | None = None,
) -> RecoveryEvent:
    now = utcnow()
    ev = RecoveryEvent(
        id=f"rec_{secrets.token_hex(6)}",
        user_id=user_id,
        conversation_id=conversation_id,
        event_type=event_type[:48],
        state=state if state in RECOVERY_STATES else "DETECTED",
        idempotency_key=idempotency_key[:120] if idempotency_key else None,
        details_json=details or {},
        created_at=now,
        updated_at=now,
    )
    db.add(ev)
    metrics.inc("recovery_events_total")
    return ev


def reconcile_user_execution_state(
    db: Session,
    user: User,
    *,
    conversation_id: str | None = None,
    trigger: str = "client_reconnect",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Reconcile authoritative PostgreSQL state after interruption, timeout, refresh, or drift.

    Transitions cleanly through:
    DETECTED -> RECONCILED -> (RECOVERABLE | BLOCKED) -> USER_REVIEW | COMPLETED
    """
    now = now_utc or utcnow()
    transitions: list[str] = ["DETECTED", "RECONCILED"]
    issues: list[dict[str, Any]] = []
    replacements: list[dict[str, Any]] = []
    requires_fresh_authorization = False

    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user.id)
    )
    policy = compute_effective_policy(user.profile, cart)

    # 1. Inspect cart items & live restaurant availability / safety drift
    cart_total = 0
    cart_restaurant_unavailable = False
    if cart and cart.items:
        if cart.restaurant is not None:
            avail_err = check_restaurant_available(cart.restaurant, user.profile.city, now)
            if avail_err is not None:
                cart_restaurant_unavailable = True
                issues.append(
                    {
                        "code": avail_err["code"],
                        "severity": "blocking",
                        "message": avail_err["message"],
                    }
                )
        for ci in cart.items:
            if ci.dish is None:
                continue
            cart_total += int(ci.dish.price) * int(ci.quantity)
            safety_err = check_dish_safety(ci.dish, policy)
            if safety_err is not None:
                issues.append(
                    {
                        "code": safety_err["code"],
                        "severity": "blocking",
                        "message": safety_err["message"],
                    }
                )
        if cart_total > policy.effective_budget:
            issues.append(
                {
                    "code": "BUDGET_EXCEEDED",
                    "severity": "blocking",
                    "message": f"Current cart total ₹{cart_total} exceeds your active budget of ₹{policy.effective_budget}.",
                }
            )

    # 2. Inspect active pending confirmation for expiry, staleness, or price drift
    pending_conf: Confirmation | None = None
    conv: Conversation | None = None
    if conversation_id:
        conv = db.scalar(
            select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
        )
        if conv and conv.pending_confirmation_id:
            pending_conf = db.get(Confirmation, conv.pending_confirmation_id)
    if pending_conf is None:
        pending_conf = db.scalar(
            select(Confirmation)
            .where(
                Confirmation.user_id == user.id,
                Confirmation.consumed_at.is_(None),
                Confirmation.invalidated_at.is_(None),
            )
            .order_by(Confirmation.created_at.desc())
            .limit(1)
        )

    confirmation_status = "none"
    if pending_conf is not None:
        if pending_conf.consumed_at is not None:
            confirmation_status = "already_completed"
        elif pending_conf.invalidated_at is not None:
            confirmation_status = "invalidated"
            requires_fresh_authorization = True
            issues.append(
                {
                    "code": "CONFIRMATION_INVALIDATED",
                    "severity": "review",
                    "message": "Your previous order preview was invalidated after a change. Generate a fresh preview before ordering.",
                }
            )
        elif now >= _ensure_utc(pending_conf.expires_at):
            pending_conf.invalidated_at = now
            if conv and conv.pending_confirmation_id == pending_conf.id:
                conv.pending_confirmation_id = None
            confirmation_status = "expired"
            requires_fresh_authorization = True
            issues.append(
                {
                    "code": "CONFIRMATION_EXPIRED",
                    "severity": "review",
                    "message": "Your previous order preview expired after 5 minutes. Please review a fresh preview.",
                }
            )
        elif cart is not None and (
            pending_conf.cart_version != cart.version
            or pending_conf.profile_version != user.profile.version
            or pending_conf.total_amount != cart_total
            or cart_restaurant_unavailable
        ):
            # Price shift, cart version drift, profile change, or restaurant closure invalidates snapshot!
            drift_reason = (
                "restaurant availability changed"
                if cart_restaurant_unavailable
                else ("item price changed" if pending_conf.total_amount != cart_total else "cart or profile changed")
            )
            pending_conf.invalidated_at = now
            if conv and conv.pending_confirmation_id == pending_conf.id:
                conv.pending_confirmation_id = None
            confirmation_status = "drift_invalidated"
            requires_fresh_authorization = True
            issues.append(
                {
                    "code": "PRICE_OR_SNAPSHOT_DRIFT",
                    "severity": "review",
                    "message": (
                        f"Your previous preview (₹{pending_conf.total_amount}) was invalidated because {drift_reason}. "
                        "A fresh preview and explicit authorization are required."
                    ),
                }
            )
        else:
            confirmation_status = "valid"

    # 3. Check active group sessions for stale previews
    group_ids = db.scalars(select(GroupMember.session_id).where(GroupMember.user_id == user.id)).all()
    if group_ids:
        open_groups = db.scalars(
            select(GroupSession).where(GroupSession.id.in_(group_ids), GroupSession.status == "OPEN")
        ).all()
        for grp in open_groups:
            if grp.pending_confirmation_id:
                gconf = db.get(Confirmation, grp.pending_confirmation_id)
                if gconf and (gconf.cart_version != grp.version or now >= _ensure_utc(gconf.expires_at)):
                    gconf.invalidated_at = now
                    grp.pending_confirmation_id = None
                    requires_fresh_authorization = True
                    issues.append(
                        {
                            "code": "GROUP_PREVIEW_STALE",
                            "severity": "review",
                            "message": f"Group session '{grp.title}' changed since its preview; host must preview again.",
                        }
                    )

    # 4. Generate safe replacement plans when cart restaurant/item became unavailable
    if cart_restaurant_unavailable or any(i["code"] in {"CLOSED_RESTAURANT", "DIET_CONFLICT", "ALLERGEN_CONFLICT"} for i in issues):
        from backend.app.optimizer import optimize_meal_plans_service

        opt = optimize_meal_plans_service(
            db,
            user,
            mode="best_value",
            budget=policy.effective_budget,
            max_plans=2,
            now_utc=now,
        )
        replacements = opt.get("plans") or []

    # 5. Latest authoritative order state (never trust client or LLM memory)
    latest_order = db.scalar(
        select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(1)
    )

    # Determine final state machine state
    has_blocking = any(i["severity"] == "blocking" for i in issues)
    if not issues:
        final_state = "COMPLETED"
        transitions.append("COMPLETED")
        summary = "Authoritative PostgreSQL state is consistent with no pending recovery actions."
    elif has_blocking and not replacements:
        final_state = "BLOCKED"
        transitions.extend(["BLOCKED", "USER_REVIEW"])
        summary = "Blocking issue detected in active cart; user review required before ordering."
    else:
        final_state = "USER_REVIEW"
        transitions.extend(["RECOVERABLE", "USER_REVIEW"])
        summary = (
            "State reconciled from PostgreSQL. Review updated status and generate a fresh preview "
            "before confirming any order."
        )

    ev = record_recovery_event(
        db,
        user_id=user.id,
        conversation_id=conversation_id,
        event_type=trigger,
        state=final_state,
        details={
            "transitions": transitions,
            "issue_codes": [i["code"] for i in issues],
            "confirmation_status": confirmation_status,
            "requires_fresh_authorization": requires_fresh_authorization,
        },
    )
    db.commit()

    return {
        "ok": True,
        "recovery_id": ev.id,
        "state": final_state,
        "transitions": transitions,
        "summary": summary,
        "requires_fresh_authorization": requires_fresh_authorization,
        "confirmation_status": confirmation_status,
        "issues": issues,
        "safe_replacements": replacements,
        "authoritative_cart": {
            "item_count": sum(ci.quantity for ci in cart.items) if cart else 0,
            "total_amount": cart_total,
            "version": cart.version if cart else 1,
        },
        "latest_order": (
            {
                "order_id": latest_order.id,
                "status": latest_order.status,
                "total_amount": latest_order.total_amount,
                "placed_at": latest_order.placed_at.isoformat(),
            }
            if latest_order
            else None
        ),
    }


def list_recovery_events_service(db: Session, user: User, limit: int = 10) -> dict[str, Any]:
    rows = db.scalars(
        select(RecoveryEvent)
        .where(RecoveryEvent.user_id == user.id)
        .order_by(RecoveryEvent.created_at.desc())
        .limit(max(1, min(limit, 30)))
    ).all()
    return {
        "ok": True,
        "events": [
            {
                "id": r.id,
                "event_type": r.event_type,
                "state": r.state,
                "conversation_id": r.conversation_id,
                "details": r.details_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }
