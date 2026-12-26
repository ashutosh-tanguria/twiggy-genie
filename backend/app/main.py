from __future__ import annotations

import time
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
from backend.app.observability import log_structured_event, metrics, tracer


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


class SecurityHeadersAndTelemetryMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        t0 = time.perf_counter()
        with tracer.start_as_current_span(f"{request.method} {request.url.path}"):
            response = await call_next(request)
        duration_ms = (time.perf_counter() - t0) * 1000.0
        metrics.record_api_request(duration_ms, response.status_code)
        response.headers.setdefault("X-Request-ID", req_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), payment=()")
        if response.status_code >= 500:
            log_structured_event(
                "http_error_5xx",
                request_id=req_id,
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=round(duration_ms, 2),
            )
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    app_mcp_server = build_mcp_server(stateless_http=True)
    app_mcp_asgi = MCPBearerAuthASGI(app_mcp_server.streamable_http_app())

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        engine = get_engine()
        log_structured_event("service_startup", version="3.0.1")
        async with app_mcp_server.session_manager.run():
            yield
        # Graceful shutdown: cleanly dispose DB connection pool
        engine.dispose()
        log_structured_event("service_shutdown", version="3.0.1")

    app = FastAPI(
        title="Twiggy Genie V3.0.1 API & MCP Server",
        version="3.0.1",
        lifespan=lifespan,
    )

    allowed_origins = [o.strip() for o in settings.web_origin.split(",") if o.strip()]
    has_https_origin = any(o.startswith("https://") for o in allowed_origins)
    if not has_https_origin:
        if "http://localhost:3000" not in allowed_origins:
            allowed_origins.append("http://localhost:3000")
        if "http://127.0.0.1:3000" not in allowed_origins:
            allowed_origins.append("http://127.0.0.1:3000")

    app.add_middleware(SecurityHeadersAndTelemetryMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Mcp-Session-Id", "X-Request-ID"],
    )

    app.include_router(router)

    # Register exact `/mcp` route with NO trailing-slash redirect for remote Streamable HTTP MCP clients
    app.router.routes.append(ExactPathASGIRoute("/mcp", app_mcp_asgi))

    return app


app = create_app()
