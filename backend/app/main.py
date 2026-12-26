from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.routing import BaseRoute, Match
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.app.api import router
from backend.app.config import get_settings
from backend.app.db import get_engine
from backend.app.mcp_server import MCPBearerAuthASGI, build_mcp_server


class ExactPathASGIRoute(BaseRoute):
    """Route an exact ASGI path (e.g. '/mcp') directly to an ASGI app without trailing-slash redirects."""

    def __init__(self, path: str, app: ASGIApp) -> None:
        self.path = path
        self.app = app

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if scope["type"] == "http" and scope.get("path") == self.path:
            return Match.FULL, {}
        return Match.NONE, {}

    async def handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", req_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    app_mcp_server = build_mcp_server(stateless_http=True)
    app_mcp_asgi = MCPBearerAuthASGI(app_mcp_server.streamable_http_app())

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        get_engine()
        async with app_mcp_server.session_manager.run():
            yield

    app = FastAPI(
        title="Twiggy Genie V2.0 API & MCP Server",
        version="2.0.0",
        lifespan=lifespan,
    )

    allowed_origins = [o.strip() for o in settings.web_origin.split(",") if o.strip()]
    if "http://localhost:3000" not in allowed_origins:
        allowed_origins.append("http://localhost:3000")
    if "http://127.0.0.1:3000" not in allowed_origins:
        allowed_origins.append("http://127.0.0.1:3000")

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id"],
    )

    app.include_router(router)

    # Register exact `/mcp` route with NO trailing-slash redirect for remote Streamable HTTP MCP clients
    app.router.routes.append(ExactPathASGIRoute("/mcp", app_mcp_asgi))

    return app


app = create_app()
