"""Standalone public-data MCP surface for the CIATTO fork."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi_mcp import FastApiMCP
from limits import parse
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from findata.api.mcp_app import mcp_app
from findata.http_client import close_client

# Match the upstream public Worker. Never serve the underlying REST or code tools.
PUBLIC_TOOLS = (
    "bcb_series",
    "bcb_ptax",
    "bcb_focus",
    "ibge_indicator",
    "ibge_ipca_breakdown",
    "ipea_series",
    "ipea_search",
    "tesouro_siconfi",
    "cvm_fund",
    "openfinance_directory",
)
BURST = parse("20/10 seconds")
SUSTAINED = parse("60/minute")


class McpEndpoint:
    def __init__(self, transport: StreamableHTTPSessionManager) -> None:
        self.transport = transport
        self.limiter = MovingWindowRateLimiter(MemoryStorage())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Bound the single instance globally; do not trust forwarded headers from clients.
        if not self.limiter.hit(BURST, "mcp") or not self.limiter.hit(SUSTAINED, "mcp"):
            await JSONResponse({"error": "rate_limited"}, 429, headers={"Retry-After": "60"})(
                scope, receive, send
            )
            return
        await self.transport.handle_request(scope, receive, send)


def create_app() -> FastAPI:
    hosts = ["127.0.0.1:*", "localhost:*", "testserver"]
    public_host = os.getenv("FINDATA_MCP_PUBLIC_HOST", "").strip()
    if public_host:
        hosts.append(public_host)
    curated = FastApiMCP(mcp_app, name="ciatto-openfindata", include_operations=list(PUBLIC_TOOLS))
    transport = StreamableHTTPSessionManager(
        app=curated.server,
        stateless=True,
        json_response=True,
        max_request_body_size=64 * 1024,
        security_settings=TransportSecuritySettings(allowed_hosts=hosts, allowed_origins=[]),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with transport.run():
            try:
                yield
            finally:
                await close_client()

    service = FastAPI(
        title="CIATTO OpenFinData",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    service.router.routes.append(Route("/mcp", McpEndpoint(transport), methods=["POST"]))

    @service.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "ciatto-openfindata", "mcp": "/mcp"}

    return service
