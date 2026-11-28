"""MCP at /mcp (stateless Streamable HTTP, JSON responses). Apps sign in with a Places, Please account (see
places_please.services.oauth) or send an API key.

Lets an assistant read a company's shows, breakdowns, conflicts and schedule, suggest scenes for a night,
and (with a read and write key) build, publish and announce. Each HTTP request gets its own short-lived
session manager, so nothing has to outlive a Lambda invocation."""

import json
from contextvars import ContextVar
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import Receive, Scope, Send

from places_please import mcp_tools
from places_please.services.apikeys import KeyPrincipal, principal_for
from places_please.services.base import Ctx, ServiceError

_principal: ContextVar[KeyPrincipal] = ContextVar("places_please_mcp_principal")

INSTRUCTIONS = (
    "Places, Please schedules rehearsals for a community theater company. Dates are YYYY-MM-DD and times "
    "HH:MM in the show's timezone. Start with list_shows. When signed in as a person, you can do what they "
    "can do in the app: use my_calls and my_line_notes for an actor's own schedule and notes. Conflicts: hard"
    " means can't come, soft means would rather not, partial means arriving late or leaving early, elsewhere "
    "means another show has called them."
)


def build_server(ctx: Ctx) -> MCPServer[Any]:
    mcp: MCPServer[Any] = MCPServer("Places, Please", instructions=INSTRUCTIONS, version="1")
    mcp_tools.register_all(mcp_tools.Tools(mcp, ctx, _principal.get))
    return mcp


class McpEndpoint:
    """An ASGI app (a class, so Starlette routes to it as an app rather than a request handler)."""

    def __init__(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.lowlevel = build_server(ctx)._lowlevel_server  # noqa: SLF001

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        ctx, lowlevel = self.ctx, self.lowlevel
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        try:
            principal = principal_for(ctx, headers.get("authorization"))
        except ServiceError as err:
            # Tells an app where to sign the person in (RFC 9728), so connecting needs only the address.
            metadata = f"{ctx.app_url.rstrip('/')}/.well-known/oauth-protected-resource"
            challenge = f'Bearer resource_metadata="{metadata}"' if err.status == 401 else None
            await _json(send, err.status, {"error": err.message}, challenge)
            return
        token = _principal.set(principal)
        try:
            manager = StreamableHTTPSessionManager(
                app=lowlevel,
                json_response=True,
                stateless=True,
                # API Gateway and CloudFront set the Host; an API key is required, so rebinding doesn't apply.
                security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
            )
            async with manager.run():
                await manager.handle_request({**scope, "path": "/mcp"}, receive, send)
        finally:
            _principal.reset(token)


async def _json(send: Send, status: int, body: dict[str, Any], challenge: str | None = None) -> None:
    raw = json.dumps(body).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())]
    if challenge:
        headers.append((b"www-authenticate", challenge.encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": raw})
