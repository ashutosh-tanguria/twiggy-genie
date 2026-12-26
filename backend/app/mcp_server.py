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

from backend.app.auth import ALL_MCP_SCOPES, authenticate_token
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
from backend.app.models import McpAccessToken, User, utcnow
from backend.app.observability import metrics

# Per-request authenticated user identity & granted scopes set strictly by Bearer auth middleware.
mcp_current_user_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "mcp_current_user_id", default=None
)
mcp_current_scopes: contextvars.ContextVar[frozenset[str] | None] = contextvars.ContextVar(
    "mcp_current_scopes", default=None
)

# Per-tool least-privilege scope requirements (evaluator & standard access tokens grant all scopes)
MCP_TOOL_REQUIRED_SCOPE: dict[str, str] = {
    "search_restaurants": "catalogue:read",
    "get_menu": "catalogue:read",
    "view_cart": "cart:read",
    "add_to_cart": "cart:write",
    "update_cart_item": "cart:write",
    "remove_from_cart": "cart:write",
    "preview_order": "orders:preview",
    "place_order": "orders:place",
    "track_order": "orders:track",
    "cancel_order": "orders:cancel",
}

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


# Real MCP Apps UI resource URIs (sandboxed HTML, zero credentials, host-mediated postMessage)
MCP_APP_MIME_TYPE = "text/html;profile=mcp-app"
MCP_APP_RESOURCES: dict[str, dict[str, str]] = {
    "ui://twiggy-genie/recommendations": {
        "name": "Twiggy Genie Recommendations View",
        "description": "Interactive SafeCart-verified restaurant & dish recommendation card for MCP Apps hosts.",
    },
    "ui://twiggy-genie/meal-plan": {
        "name": "Twiggy Genie Meal Plan View",
        "description": "Constraint-aware meal plan summary card for MCP Apps hosts.",
    },
    "ui://twiggy-genie/cart": {
        "name": "Twiggy Genie Live Cart View",
        "description": "Server-validated cart summary with SafeCart policy badges for MCP Apps hosts.",
    },
    "ui://twiggy-genie/preview": {
        "name": "Twiggy Genie ConfirmLock Preview",
        "description": "Order preview & human-consent summary card (no embedded credentials or auto-place).",
    },
    "ui://twiggy-genie/tracking": {
        "name": "Twiggy Genie Order Tracking View",
        "description": "5-stage simulated order lifecycle timeline & decision receipt summary.",
    },
}


def _render_mcp_app_html(view_kind: str, title: str, subtitle: str) -> str:
    """Return a minimal, self-contained, CSP-clean MCP App HTML resource (no credentials, no external scripts)."""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{title}</title>
<style>
  body {{ margin:0; font-family:system-ui,-apple-system,sans-serif; background:#faf7f2; color:#1f1c19; padding:14px; }}
  .card {{ background:#fff; border:1px solid #e6ddd0; border-radius:14px; padding:14px; box-shadow:0 1px 3px rgba(0,0,0,.04); }}
  .hdr {{ display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid #efe7dc; padding-bottom:8px; margin-bottom:10px; }}
  .badge {{ font-size:11px; font-weight:700; padding:3px 8px; border-radius:999px; background:#fff1e6; color:#d95d16; }}
  .title {{ font-weight:700; font-size:15px; margin:0; }}
  .sub {{ font-size:12px; color:#6b6258; margin:3px 0 0; }}
  pre {{ background:#faf7f2; border:1px solid #e6ddd0; border-radius:10px; padding:10px; font-size:11px; overflow:auto; max-height:280px; white-space:pre-wrap; }}
  .foot {{ font-size:11px; color:#6b6258; margin-top:8px; }}
</style>
</head>
<body>
  <div class="card">
    <div class="hdr">
      <div>
        <h1 class="title">{title}</h1>
        <p class="sub">{subtitle}</p>
      </div>
      <span class="badge">Twiggy Genie · {view_kind}</span>
    </div>
    <div id="content"><p class="sub">Waiting for host-mediated tool result via MCP Apps postMessage...</p></div>
    <p class="foot">Simulated commerce · SafeCart &amp; ConfirmLock enforced server-side · No credentials exposed to UI resource.</p>
  </div>
<script>
(function() {{
  function esc(s) {{ return String(s).replace(/[&<>"]/g, function(c) {{ return ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}})[c]; }}); }}
  window.addEventListener("message", function(ev) {{
    var msg = ev.data || {{}};
    if (msg.method === "ui/notifications/tool-result" && msg.params) {{
      var el = document.getElementById("content");
      if (el) el.innerHTML = "<pre>" + esc(JSON.stringify(msg.params, null, 2)) + "</pre>";
    }}
  }});
  try {{ window.parent.postMessage({{ jsonrpc: "2.0", method: "ui/notifications/initialized", params: {{ view: "{view_kind}" }} }}, "*"); }} catch (e) {{}}
}})();
</script>
</body>
</html>"""


def _auth_error() -> dict[str, Any]:
    return {
        "ok": False,
        "code": "AUTH_REQUIRED",
        "message": "Valid bearer authentication is required for all MCP tools.",
        "details": {},
        "retryable": False,
    }


def _check_mcp_scope(tool_name: str) -> dict[str, Any] | None:
    granted = mcp_current_scopes.get()
    if granted is None:
        return None
    required = MCP_TOOL_REQUIRED_SCOPE.get(tool_name)
    if required and required not in granted:
        metrics.inc("mcp_scope_denials_total")
        return {
            "ok": False,
            "code": "INSUFFICIENT_SCOPE",
            "message": f"Your MCP access token lacks required permission '{required}' for tool '{tool_name}'.",
            "details": {"tool_name": tool_name, "required_scope": required, "granted_scopes": sorted(granted)},
            "retryable": False,
        }
    return None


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
            "Supports sort_by in ('relevance', 'rating', 'price', 'eta', 'distance'). "
            "Returns matching dishes, applied constraints, and safe near-miss explanations if no exact match."
        ),
        meta={"ui": {"resourceUri": "ui://twiggy-genie/recommendations"}},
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
        sort_by: str = "relevance",
    ) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            if (sc_err := _check_mcp_scope("search_restaurants")) is not None:
                return sc_err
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
                sort_by=sort_by,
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
            if (sc_err := _check_mcp_scope("get_menu")) is not None:
                return sc_err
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
            if (sc_err := _check_mcp_scope("add_to_cart")) is not None:
                return sc_err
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
            if (sc_err := _check_mcp_scope("update_cart_item")) is not None:
                return sc_err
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
            if (sc_err := _check_mcp_scope("remove_from_cart")) is not None:
                return sc_err
            return remove_from_cart_service(db, user, dish_id=dish_id)

    @mcp.tool(
        name="view_cart",
        description=(
            "Return the authenticated user's current cart, items, server-calculated total, ETA, "
            "active profile and persisted chat constraints, and any blocked items."
        ),
        meta={"ui": {"resourceUri": "ui://twiggy-genie/cart"}},
    )
    def view_cart() -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            if (sc_err := _check_mcp_scope("view_cart")) is not None:
                return sc_err
            return build_cart_view(db, user)

    @mcp.tool(
        name="preview_order",
        description=(
            "Validate the entire cart and create an immutable 5-minute order preview with a cryptographically "
            "random single-use confirmation_id. Flags requires_high_value_ack when total exceeds ₹2,000."
        ),
        meta={"ui": {"resourceUri": "ui://twiggy-genie/preview"}},
    )
    def preview_order() -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            if (sc_err := _check_mcp_scope("preview_order")) is not None:
                return sc_err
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
            if (sc_err := _check_mcp_scope("place_order")) is not None:
                return sc_err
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
        meta={"ui": {"resourceUri": "ui://twiggy-genie/tracking"}},
    )
    def track_order(order_id: str) -> dict[str, Any]:
        with get_session_factory()() as db:
            user = _load_mcp_user(db)
            if user is None:
                return _auth_error()
            if (sc_err := _check_mcp_scope("track_order")) is not None:
                return sc_err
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
            if (sc_err := _check_mcp_scope("cancel_order")) is not None:
                return sc_err
            return cancel_order_service(db, user, order_id=order_id)

    # Register real MCP Apps UI resources (sandboxed HTML, zero credentials)
    @mcp.resource(
        "ui://twiggy-genie/recommendations",
        name="Twiggy Genie Recommendations View",
        description=MCP_APP_RESOURCES["ui://twiggy-genie/recommendations"]["description"],
        mime_type=MCP_APP_MIME_TYPE,
        meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}},
    )
    def ui_recommendations() -> str:
        return _render_mcp_app_html(
            "recommendations",
            "Twiggy Genie · Food Recommendations",
            "SafeCart-verified restaurants, dishes, prices, ETAs, and declared allergen metadata.",
        )

    @mcp.resource(
        "ui://twiggy-genie/meal-plan",
        name="Twiggy Genie Meal Plan View",
        description=MCP_APP_RESOURCES["ui://twiggy-genie/meal-plan"]["description"],
        mime_type=MCP_APP_MIME_TYPE,
        meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}},
    )
    def ui_meal_plan() -> str:
        return _render_mcp_app_html(
            "meal-plan",
            "Twiggy Genie · Constraint-Aware Meal Plan",
            "Multi-diner & smart combo options respecting diet, allergens, budget, and ETA.",
        )

    @mcp.resource(
        "ui://twiggy-genie/cart",
        name="Twiggy Genie Live Cart View",
        description=MCP_APP_RESOURCES["ui://twiggy-genie/cart"]["description"],
        mime_type=MCP_APP_MIME_TYPE,
        meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}},
    )
    def ui_cart() -> str:
        return _render_mcp_app_html(
            "cart",
            "Twiggy Genie · Live SafeCart",
            "Authoritative PostgreSQL cart items, server-calculated total, and active policy checks.",
        )

    @mcp.resource(
        "ui://twiggy-genie/preview",
        name="Twiggy Genie ConfirmLock Preview",
        description=MCP_APP_RESOURCES["ui://twiggy-genie/preview"]["description"],
        mime_type=MCP_APP_MIME_TYPE,
        meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}},
    )
    def ui_preview() -> str:
        return _render_mcp_app_html(
            "preview",
            "Twiggy Genie · ConfirmLock Order Preview",
            "Immutable 5-minute order preview — requires genuine user confirmation before placement.",
        )

    @mcp.resource(
        "ui://twiggy-genie/tracking",
        name="Twiggy Genie Order Tracking View",
        description=MCP_APP_RESOURCES["ui://twiggy-genie/tracking"]["description"],
        mime_type=MCP_APP_MIME_TYPE,
        meta={"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}},
    )
    def ui_tracking() -> str:
        return _render_mcp_app_html(
            "tracking",
            "Twiggy Genie · Live Order Tracking & Receipt",
            "5-stage simulated order timeline and evidence-backed order decision receipt.",
        )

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
                user, payload = authenticate_token(db, token)
                user_id = user.id
                raw_scopes = payload.get("scp")
                if isinstance(raw_scopes, list):
                    granted_scopes: frozenset[str] = frozenset(str(s) for s in raw_scopes)
                else:
                    # Backward-compatible full permissions for evaluator & standard session tokens
                    granted_scopes = frozenset(ALL_MCP_SCOPES)
                # Update audit timestamp for personal MCP tokens without logging secrets
                if payload.get("typ") == "mcp_personal" and payload.get("jti"):
                    rec = db.get(McpAccessToken, str(payload["jti"]))
                    if rec is not None:
                        rec.last_used_at = utcnow()
                        db.commit()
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

        metrics.inc("mcp_requests_total")
        ctx_token = mcp_current_user_id.set(user_id)
        scp_token = mcp_current_scopes.set(granted_scopes)
        try:
            await self.inner_app(scope, receive, send)
        finally:
            mcp_current_scopes.reset(scp_token)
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
