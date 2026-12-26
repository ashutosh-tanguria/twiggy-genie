"""Genie Recovery — PostgreSQL-backed request-level idempotency & mutation safety.

Replaces fragile time-window-only deduplication for state-changing endpoints
(cart edits, batch plan applies, confirmations, group mutations) with durable
per-user request-key idempotency records.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models import IdempotencyRecord, utcnow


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
    """Check if this user + endpoint + idempotency_key was already processed.

    Returns (record_id, cached_or_error_response):
    - (None, None): no idempotency key supplied.
    - (record_id, None): fresh key; caller should execute and store response.
    - (record_id, response_dict): duplicate key; return stored response (or conflict error if payload differs).
    """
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
