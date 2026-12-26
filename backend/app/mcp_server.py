from __future__ import annotations

import contextvars
import json
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.app.auth import authenticate_token
from backend.app.commerce import (
    add_to_cart_service,
    build_cart_view,
    cancel_order_service,
    get_menu_service,
    place_order_service,
    preview_order_service,
    remove_from_cart_service,
    search_restaurants_service,
    track_order_service,
    update_cart_item_service,
)
from backend.app.db import get_session_factory
from backend.app.models import User

# Per-request authenticated user identity set strictly by Bearer auth middleware or verified agent context.
mcp_current_user_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "mcp_current_user_id", default=None
)

# Exact 10 approved MCP tools (8 mandatory + 2 cart edit tools)
ALL_MCP_TOOL_NAMES: tuple[str, ...] = (
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
    "update_cart_item",
    "remove_from_cart",
)

# Genie LLM tool list — STRICTLY EXCLUDES `place_order` and `acknowledge_high_value` (Owner Decision #1)
GENIE_ALLOWED_TOOL_NAMES: tuple[str, ...] = (
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "update_cart_item",
    "remove_from_cart",
    "view_cart",
    "preview_order",
    "track_order",
    "cancel_order",
)


def _load_mcp_user(db: Session) -> User | None:
    uid = mcp_current_user_id.get()
    if not uid:
        return None
    return db.scalar(
        select(User).options(selectinload(User.profile), selectinload(User.cart)).where(User.id == uid)
    )


def _auth_error() -> dict[str, Any]:
    return {
        "ok": False,
        "code": "AUTH_REQUIRED",
        "message": "Valid bearer authentication is required for all MCP tools.",
        "details": {},
        "retryable": False,
    }


def build_mcp_server(*, stateless_http: bool = True) -> FastMCP:
    mcp = FastMCP(
        name="Twiggy Genie MCP Server",
        instructions=(
            "Authenticated food commerce MCP server for Twiggy Genie. "
            "All dietary, allergen, city, budget, restaurant availability, and order confirmation policies "
            "are enforced server-side. Never fabricate dishes, prices, or confirmation IDs."
        ),
        streamable_http_path="/mcp",
        stateless_http=stateless_http,
        json_response=False,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @mcp.tool(
        name="search_restaurants",
        description=(
            "Search open restaurants and safe matching dishes in the authenticated user's profile city. "
            "Enforces profile + persisted chat diet, allergen, budget, and ETA rules automatically. "
            "Returns matching dishes, applied constraints, and safe near-miss explanations if no exact match."
        ),
    )
    def search_restaurants(
        query: str | None = None,
        cuisine: str | None = None,
        city: str | None = None,
        diet: str | None = None,
        exclude_allergens: list[str] | None = None,
        max_price: int | None = None,
        max_total: int | None = None,
        max_eta_minutes: int | None = None,
        min_rating: float | None = None,
        spice_level: int | None = None,
        min_spice_level: int | None = None,
        max_spice_level: int | None = None,
        quantity: int = 1,
        limit: int = 10,
    ) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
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
                min_spice_level=min_spice_level,
                max_spice_level=max_spice_level,
                quantity=quantity,
                limit=limit,
            )

    @mcp.tool(
        name="get_menu",
        description=(
            "Retrieve the safe filtered menu for a specific restaurant_id (e.g., R001) in the user's city. "
            "Automatically enforces restaurant open status, diet, allergens, budget, and ETA policies. "
            "Raw untrusted restaurant descriptions are intentionally omitted."
        ),
    )
    def get_menu(
        restaurant_id: str,
        query: str | None = None,
        diet: str | None = None,
        exclude_allergens: list[str] | None = None,
        max_price: int | None = None,
        max_eta_minutes: int | None = None,
        min_spice_level: int | None = None,
        max_spice_level: int | None = None,
    ) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return get_menu_service(
                db,
                user,
                restaurant_id=restaurant_id,
                query=query,
                diet=diet,
                exclude_allergens=exclude_allergens,
                max_price=max_price,
                max_eta_minutes=max_eta_minutes,
                min_spice_level=min_spice_level,
                max_spice_level=max_spice_level,
            )

    @mcp.tool(
        name="add_to_cart",
        description=(
            "Add a dish (by exact dish_id such as D0001) and positive integer quantity to the user's cart. "
            "Deterministically validates city, open status, diet, Jain, allergens, single-restaurant rule, "
            "resulting total vs active budget, and ETA before mutating."
        ),
    )
    def add_to_cart(dish_id: str, quantity: int = 1) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return add_to_cart_service(db, user, dish_id=dish_id, quantity=quantity)

    @mcp.tool(
        name="update_cart_item",
        description=(
            "Update the quantity of an existing dish_id in the user's cart (0 removes the item). "
            "Revalidates full resulting cart safety, budget, and ETA, and invalidates stale previews."
        ),
    )
    def update_cart_item(dish_id: str, quantity: int) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return update_cart_item_service(db, user, dish_id=dish_id, quantity=quantity)

    @mcp.tool(
        name="remove_from_cart",
        description="Remove a dish_id from the user's active cart and invalidate any stale preview.",
    )
    def remove_from_cart(dish_id: str) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return remove_from_cart_service(db, user, dish_id=dish_id)

    @mcp.tool(
        name="view_cart",
        description=(
            "Return the authenticated user's current cart, items, server-calculated total, ETA, "
            "active profile and persisted chat constraints, and any blocked items."
        ),
    )
    def view_cart() -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return build_cart_view(db, user)

    @mcp.tool(
        name="preview_order",
        description=(
            "Validate the entire cart and create an immutable 5-minute order preview with a cryptographically "
            "random single-use confirmation_id. Flags requires_high_value_ack when total exceeds ₹2,000."
        ),
    )
    def preview_order() -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return preview_order_service(db, user)

    @mcp.tool(
        name="place_order",
        description=(
            "Place an order using a valid, unexpired, single-use confirmation_id from preview_order. "
            "Orders above ₹2,000 require acknowledge_high_value=true after explicit user confirmation. "
            "External MCP hosts are responsible for obtaining genuine human consent before invoking this tool."
        ),
    )
    def place_order(confirmation_id: str, acknowledge_high_value: bool = False) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return place_order_service(
                db,
                user,
                confirmation_id=confirmation_id,
                acknowledge_high_value=acknowledge_high_value,
            )

    @mcp.tool(
        name="track_order",
        description=(
            "Track an authenticated user's order by order_id. Reconciles the 5-minute simulated lifecycle "
            "(PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED) from persisted timestamps."
        ),
    )
    def track_order(order_id: str) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return track_order_service(db, user, order_id=order_id)

    @mcp.tool(
        name="cancel_order",
        description=(
            "Cancel an authenticated user's order by order_id. Only allowed while status is PLACED or ACCEPTED "
            "(before PREPARING)."
        ),
    )
    def cancel_order(order_id: str) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            return cancel_order_service(db, user, order_id=order_id)

    return mcp


class MCPBearerAuthASGI:
    """ASGI wrapper enforcing Bearer JWT auth on every request to /mcp before reaching Streamable HTTP."""

    def __init__(self, inner_app: ASGIApp) -> None:
        self.inner_app = inner_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.inner_app(scope, receive, send)
            return

        # Allow CORS preflight OPTIONS without auth
        if scope.get("method", "").upper() == "OPTIONS":
            await self.inner_app(scope, receive, send)
            return

        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            resp = JSONResponse(
                status_code=401,
                content={
                    "ok": False,
                    "code": "AUTH_REQUIRED",
                    "message": "Missing Authorization: Bearer <token> header for /mcp.",
                },
                headers={"WWW-Authenticate": 'Bearer realm="twiggy-genie-mcp"'},
            )
            await resp(scope, receive, send)
            return

        token = auth_header[7:].strip()
        try:
            with get_session_factory()() as db:
                user, _payload = authenticate_token(db, token)
                user_id = user.id
        except Exception as exc:
            detail = getattr(exc, "detail", None)
            body = (
                detail
                if isinstance(detail, dict)
                else {"ok": False, "code": "AUTH_REQUIRED", "message": "Invalid or expired bearer token."}
            )
            resp = JSONResponse(
                status_code=401,
                content=body,
                headers={"WWW-Authenticate": 'Bearer realm="twiggy-genie-mcp", error="invalid_token"'},
            )
            await resp(scope, receive, send)
            return

        ctx_token = mcp_current_user_id.set(user_id)
        try:
            await self.inner_app(scope, receive, send)
        finally:
            mcp_current_user_id.reset(ctx_token)


# Singleton MCP server instance shared by remote /mcp endpoint and Genie's in-process MCP adapter
mcp_server: FastMCP = build_mcp_server(stateless_http=True)
mcp_starlette_app = mcp_server.streamable_http_app()
authenticated_mcp_asgi = MCPBearerAuthASGI(mcp_starlette_app)


async def invoke_mcp_tool_for_user(
    user_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    allow_place_order: bool = False,
) -> dict[str, Any]:
    """Execute a tool through the official FastMCP server registry under verified user identity.

    When called by Genie's LLM loop (`allow_place_order=False`), `place_order` is strictly blocked
    at the execution boundary in addition to being excluded from the model's tool schema.
    """
    if not allow_place_order and tool_name not in GENIE_ALLOWED_TOOL_NAMES:
        return {
            "ok": False,
            "code": "FORBIDDEN_MODEL_TOOL",
            "message": f"Tool '{tool_name}' is not permitted for the Genie model.",
            "details": {"tool_name": tool_name},
            "retryable": False,
        }
    if tool_name not in ALL_MCP_TOOL_NAMES:
        return {
            "ok": False,
            "code": "NOT_FOUND",
            "message": f"Unknown MCP tool '{tool_name}'.",
            "details": {"tool_name": tool_name},
            "retryable": False,
        }

    ctx_token = mcp_current_user_id.set(user_id)
    try:
        raw_result = await mcp_server.call_tool(tool_name, arguments or {})
    except Exception as exc:
        return {
            "ok": False,
            "code": "TOOL_EXECUTION_ERROR",
            "message": f"Tool '{tool_name}' failed: {exc}",
            "details": {"tool_name": tool_name},
            "retryable": True,
        }
    finally:
        mcp_current_user_id.reset(ctx_token)

    # FastMCP.call_tool may return (content_blocks, structured_dict) or list[TextContent]
    if isinstance(raw_result, tuple) and len(raw_result) == 2 and isinstance(raw_result[1], dict):
        return raw_result[1]
    if isinstance(raw_result, dict):
        return raw_result
    if isinstance(raw_result, list) and raw_result:
        first = raw_result[0]
        text = getattr(first, "text", None)
        if isinstance(text, str):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                return {"ok": True, "text": text}
    return {"ok": True, "result": str(raw_result)}


async def get_genie_tool_schemas() -> list[dict[str, Any]]:
    """Build OpenAI/Gemini-compatible JSON schemas strictly from GENIE_ALLOWED_TOOL_NAMES (no place_order!)."""
    mcp_tools = await mcp_server.list_tools()
    schemas: list[dict[str, Any]] = []
    for t in mcp_tools:
        if t.name not in GENIE_ALLOWED_TOOL_NAMES:
            continue
        schemas.append(
            {
                "name": t.name,
                "description": t.description or "",
                "parameters": t.inputSchema or {"type": "object", "properties": {}},
            }
        )
    return schemas
