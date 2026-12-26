from __future__ import annotations

import hmac
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.config import CITY_CENTERS, get_settings
from backend.app.db import get_db
from backend.app.models import Cart, Confirmation, McpAccessToken, Profile, RevokedToken, User, utcnow
from backend.app.schemas import (
    AuthResponse,
    EvalTokenRequest,
    LoginRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    SignupRequest,
)

_password_hasher = PasswordHasher()
_bearer_scheme = HTTPBearer(auto_error=False)
_eval_rate_buckets: dict[str, deque[float]] = defaultdict(deque)
_chat_rate_buckets: dict[str, deque[float]] = defaultdict(deque)
_auth_rate_buckets: dict[str, deque[float]] = defaultdict(deque)


def _check_bucket_rate_limit(
    buckets: dict[str, deque[float]],
    key: str,
    limit: int,
    message: str,
) -> None:
    now = time.monotonic()
    bucket = buckets[key]
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"ok": False, "code": "RATE_LIMITED", "message": message},
        )
    bucket.append(now)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


ALL_MCP_SCOPES: tuple[str, ...] = (
    "catalogue:read",
    "cart:read",
    "cart:write",
    "orders:preview",
    "orders:place",
    "orders:track",
    "orders:cancel",
)

DEFAULT_SAFE_MCP_SCOPES: tuple[str, ...] = (
    "catalogue:read",
    "cart:read",
    "cart:write",
    "orders:preview",
    "orders:track",
    "orders:cancel",
)


def normalize_mcp_scopes(scopes: list[str] | None, *, include_place_order: bool = False) -> list[str]:
    if scopes is None:
        return list(ALL_MCP_SCOPES if include_place_order else DEFAULT_SAFE_MCP_SCOPES)
    if not isinstance(scopes, list) or len(scopes) == 0:
        raise ValueError(f"At least one valid MCP scope is required. Allowed: {', '.join(ALL_MCP_SCOPES)}")
    cleaned: list[str] = []
    invalid: list[str] = []
    for raw in scopes:
        if not isinstance(raw, str) or not raw.strip():
            invalid.append(str(raw))
            continue
        s = raw.strip()
        if s in ALL_MCP_SCOPES:
            cleaned.append(s)
        else:
            invalid.append(s)
    if invalid:
        raise ValueError(
            f"Invalid MCP scope(s): {', '.join(invalid)}. Allowed scopes: {', '.join(ALL_MCP_SCOPES)}"
        )
    return list(dict.fromkeys(cleaned))


def create_access_token(
    user_id: str,
    *,
    is_evaluator: bool = False,
    token_type: str | None = None,
    ttl_minutes_override: int | None = None,
    scopes: list[str] | None = None,
) -> tuple[str, int]:
    settings = get_settings()
    ttl_minutes = (
        ttl_minutes_override
        if ttl_minutes_override is not None
        else (settings.eval_token_expire_minutes if is_evaluator else settings.jwt_expire_minutes)
    )
    now = utcnow()
    exp = now + timedelta(minutes=ttl_minutes)
    payload: dict[str, object] = {
        "sub": user_id,
        "jti": str(uuid.uuid4()),
        "typ": token_type or ("eval" if is_evaluator else "access"),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if scopes is not None:
        payload["scp"] = list(scopes)
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, ttl_minutes * 60


def create_user_mcp_token(
    user_id: str,
    ttl_minutes: int = 1440,
    *,
    db: Session | None = None,
    label: str = "Personal MCP Client",
    scopes: list[str] | None = None,
) -> dict[str, object]:
    """Mint a personal, revocable, scoped MCP bearer token strictly bound to the authenticated user."""
    now = utcnow()
    ttl = max(15, min(int(ttl_minutes), 10080))
    # Default personal MCP tokens preserve full 10-tool compatibility if scopes omitted, or honor explicit least-privilege scopes
    eff_scopes = normalize_mcp_scopes(scopes, include_place_order=(scopes is None))
    token, expires_in = create_access_token(
        user_id,
        is_evaluator=False,
        token_type="mcp_personal",
        ttl_minutes_override=ttl,
        scopes=eff_scopes,
    )
    payload = decode_token(token)
    jti = str(payload["jti"])
    exp_dt = datetime.fromtimestamp(int(payload["exp"]), tz=UTC)
    masked = f"{token[:10]}...••••{token[-6:]}"

    if db is not None:
        db.add(
            McpAccessToken(
                jti=jti,
                user_id=user_id,
                label=(label or "Personal MCP Client").strip()[:80],
                token_prefix=masked[:32],
                scopes_json=eff_scopes,
                created_at=now,
                expires_at=exp_dt,
            )
        )
        db.commit()

    return {
        "ok": True,
        "token": token,
        "token_masked": masked,
        "jti": jti,
        "label": (label or "Personal MCP Client").strip()[:80],
        "scopes": eff_scopes,
        "expires_in_seconds": expires_in,
        "expires_at": exp_dt.isoformat(),
        "issued_at": now.isoformat(),
    }


def list_user_mcp_tokens(db: Session, user_id: str) -> list[dict[str, object]]:
    now = utcnow()
    rows = db.scalars(
        select(McpAccessToken)
        .where(McpAccessToken.user_id == user_id)
        .order_by(McpAccessToken.created_at.desc())
        .limit(20)
    ).all()
    out: list[dict[str, object]] = []
    for r in rows:
        exp = r.expires_at.replace(tzinfo=UTC) if r.expires_at.tzinfo is None else r.expires_at.astimezone(UTC)
        status_label = "revoked" if r.revoked_at is not None else ("expired" if exp <= now else "active")
        out.append(
            {
                "jti": r.jti,
                "label": r.label,
                "token_masked": r.token_prefix,
                "scopes": list(r.scopes_json or []),
                "status": status_label,
                "created_at": r.created_at.isoformat(),
                "expires_at": exp.isoformat(),
                "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
                "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
            }
        )
    return out


def revoke_mcp_token_by_jti(db: Session, user_id: str, jti: str) -> dict[str, object]:
    now = utcnow()
    rec = db.scalar(
        select(McpAccessToken).where(McpAccessToken.jti == jti.strip(), McpAccessToken.user_id == user_id)
    )
    if rec is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "MCP token record not found."}
    rec.revoked_at = now
    if db.get(RevokedToken, rec.jti) is None:
        db.add(RevokedToken(jti=rec.jti, expires_at=rec.expires_at))
    db.commit()
    return {"ok": True, "jti": rec.jti, "message": "MCP access token revoked."}


def decode_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"ok": False, "code": "AUTH_EXPIRED", "message": "Authentication token has expired."},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"ok": False, "code": "AUTH_REQUIRED", "message": "Invalid authentication token."},
        ) from exc
    if not payload.get("sub") or not payload.get("jti"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"ok": False, "code": "AUTH_REQUIRED", "message": "Malformed authentication token."},
        )
    return payload


def authenticate_token(db: Session, token: str) -> tuple[User, dict]:
    payload = decode_token(token)
    jti = str(payload["jti"])
    revoked = db.get(RevokedToken, jti)
    if revoked is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"ok": False, "code": "AUTH_REVOKED", "message": "Token has been revoked."},
        )
    user = db.scalar(
        select(User).options(selectinload(User.profile), selectinload(User.cart)).where(User.id == payload["sub"])
    )
    if user is None or user.profile is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"ok": False, "code": "AUTH_REQUIRED", "message": "Authenticated user not found."},
        )
    return user, payload


def revoke_token(db: Session, payload: dict) -> None:
    jti = str(payload["jti"])
    exp_ts = int(payload.get("exp", int(utcnow().timestamp()) + 3600))
    if db.get(RevokedToken, jti) is None:
        db.add(RevokedToken(jti=jti, expires_at=datetime.fromtimestamp(exp_ts, tz=UTC)))
        db.commit()


def get_current_user_and_payload(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> tuple[User, dict]:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"ok": False, "code": "AUTH_REQUIRED", "message": "Missing bearer authentication token."},
        )
    user, payload = authenticate_token(db, credentials.credentials)
    # Release read-only auth DB connection back to pool immediately (expire_on_commit=False preserves loaded objects)
    db.commit()
    # Scoped personal MCP tokens are strictly confined to /mcp and cannot bypass scopes via REST APIs
    if payload.get("typ") == "mcp_personal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "ok": False,
                "code": "MCP_TOKEN_REST_FORBIDDEN",
                "message": "Personal MCP tokens are restricted to the /mcp endpoint and cannot access REST endpoints.",
            },
        )
    return user, payload


def require_ops_access(
    x_ops_key: str | None = Header(default=None, alias="X-Ops-Key"),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> dict:
    """Enforce dedicated operational authorization for /api/ops/* endpoints (never open to ordinary users)."""
    settings = get_settings()
    configured_key = (settings.ops_api_key or "").strip()
    if x_ops_key and configured_key and hmac.compare_digest(x_ops_key.strip(), configured_key):
        return {"actor": "ops_api_key"}

    if credentials is not None and credentials.scheme.lower() == "bearer" and credentials.credentials:
        _user, payload = authenticate_token(db, credentials.credentials)
        if payload.get("role") == "ops":
            return {"actor": f"ops_user:{payload.get('sub')}"}
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "ok": False,
                "code": "OPS_ACCESS_DENIED",
                "message": "Operational authorization is required to access /api/ops/metrics.",
            },
        )

    if x_ops_key:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "ok": False,
                "code": "OPS_ACCESS_DENIED",
                "message": "Invalid operational API key.",
            },
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"ok": False, "code": "AUTH_REQUIRED", "message": "Operational credentials required."},
    )


def get_current_user(auth: tuple[User, dict] = Depends(get_current_user_and_payload)) -> User:
    return auth[0]


def profile_to_response(user: User) -> ProfileResponse:
    p = user.profile
    return ProfileResponse(
        user_id=user.id,
        email=user.email,
        name=user.name,
        city=p.city,
        address=p.address,
        lat=p.lat,
        lng=p.lng,
        diet=p.diet,
        allergens=list(p.allergens or []),
        default_budget=p.default_budget,
        version=p.version,
        personalization_enabled=bool(getattr(p, "personalization_enabled", True)),
        is_evaluator=user.is_evaluator,
    )


def signup_user(db: Session, req: SignupRequest) -> AuthResponse:
    email_norm = req.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email_norm))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"ok": False, "code": "EMAIL_EXISTS", "message": "An account with this email already exists."},
        )
    default_lat, default_lng = CITY_CENTERS[req.city]
    lat = req.lat if req.lat is not None else default_lat
    lng = req.lng if req.lng is not None else default_lng

    user = User(
        email=email_norm,
        name=req.name.strip(),
        password_hash=hash_password(req.password),
        is_evaluator=False,
    )
    db.add(user)
    db.flush()

    profile = Profile(
        user_id=user.id,
        city=req.city,
        address=req.address.strip(),
        lat=lat,
        lng=lng,
        diet=req.diet,
        allergens=list(req.allergens),
        default_budget=req.default_budget,
        version=1,
    )
    cart = Cart(user_id=user.id, version=1, restrictions={})
    db.add(profile)
    db.add(cart)
    db.commit()
    db.refresh(user)
    user.profile = profile

    token, expires_in = create_access_token(user.id, is_evaluator=False)
    return AuthResponse(token=token, expires_in=expires_in, profile=profile_to_response(user))


def login_user(db: Session, req: LoginRequest) -> AuthResponse:
    email_norm = req.email.strip().lower()
    user = db.scalar(select(User).options(selectinload(User.profile)).where(User.email == email_norm))
    if user is None or user.is_evaluator or not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"ok": False, "code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )
    token, expires_in = create_access_token(user.id, is_evaluator=False)
    return AuthResponse(token=token, expires_in=expires_in, profile=profile_to_response(user))


def check_eval_rate_limit(request: Request) -> None:
    limit = get_settings().eval_token_rate_limit_per_minute
    client_ip = request.client.host if request.client else "unknown"
    _check_bucket_rate_limit(
        _eval_rate_buckets,
        client_ip,
        limit,
        "Too many evaluation token requests. Retry shortly.",
    )


def check_chat_rate_limit(request: Request, user_id: str) -> None:
    limit = get_settings().chat_rate_limit_per_minute
    client_ip = request.client.host if request.client else "unknown"
    _check_bucket_rate_limit(
        _chat_rate_buckets,
        f"{client_ip}:{user_id}",
        limit,
        "Too many chat requests in a minute. Please wait a few seconds.",
    )


def check_auth_rate_limit(request: Request) -> None:
    limit = get_settings().auth_rate_limit_per_minute
    client_ip = request.client.host if request.client else "unknown"
    _check_bucket_rate_limit(
        _auth_rate_buckets,
        client_ip,
        limit,
        "Too many authentication attempts. Please retry shortly.",
    )


def create_evaluator_token(db: Session, req: EvalTokenRequest) -> str:
    """Create a fresh, isolated evaluator user with deterministic city-centre coordinates."""
    uid = str(uuid.uuid4())
    lat, lng = CITY_CENTERS[req.city]
    user = User(
        id=uid,
        email=f"eval-{uid}@eval.twiggy.local",
        name=f"Evaluator ({req.city})",
        password_hash=None,
        is_evaluator=True,
    )
    db.add(user)
    db.flush()

    profile = Profile(
        user_id=user.id,
        city=req.city,
        address=f"{req.city} City Centre (Simulated Eval Address)",
        lat=lat,
        lng=lng,
        diet=req.diet,
        allergens=list(req.allergens),
        default_budget=req.budget,
        version=1,
    )
    cart = Cart(user_id=user.id, version=1, restrictions={})
    db.add(profile)
    db.add(cart)
    db.commit()

    token, _ = create_access_token(user.id, is_evaluator=True)
    return token


def invalidate_pending_confirmations(db: Session, user_id: str) -> int:
    now = utcnow()
    rows = db.scalars(
        select(Confirmation).where(
            Confirmation.user_id == user_id,
            Confirmation.consumed_at.is_(None),
            Confirmation.invalidated_at.is_(None),
        )
    ).all()
    for row in rows:
        row.invalidated_at = now
    return len(rows)


def update_user_profile(db: Session, user: User, req: ProfileUpdateRequest) -> ProfileResponse:
    p = user.profile
    safety_changed = False

    if req.name is not None:
        user.name = req.name.strip()
    if req.city is not None and req.city != p.city:
        p.city = req.city
        if req.lat is None and req.lng is None:
            p.lat, p.lng = CITY_CENTERS[req.city]
        safety_changed = True
    if req.address is not None and req.address.strip() != p.address:
        p.address = req.address.strip()
        safety_changed = True
    if req.lat is not None:
        p.lat = req.lat
        safety_changed = True
    if req.lng is not None:
        p.lng = req.lng
        safety_changed = True
    if req.diet is not None and req.diet != p.diet:
        p.diet = req.diet
        safety_changed = True
    if req.allergens is not None and sorted(req.allergens) != sorted(p.allergens or []):
        p.allergens = sorted(req.allergens)
        safety_changed = True
    if req.default_budget is not None and req.default_budget != p.default_budget:
        p.default_budget = req.default_budget
        safety_changed = True
    if req.personalization_enabled is not None:
        p.personalization_enabled = bool(req.personalization_enabled)
        p.updated_at = utcnow()

    if safety_changed:
        p.version += 1
        p.updated_at = utcnow()
        invalidate_pending_confirmations(db, user.id)
        if user.cart is not None:
            user.cart.version += 1
            user.cart.updated_at = utcnow()

    db.commit()
    db.refresh(user)
    db.refresh(p)
    return profile_to_response(user)
