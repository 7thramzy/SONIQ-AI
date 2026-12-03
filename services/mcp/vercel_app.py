"""Authenticated Streamable HTTP ASGI entrypoint for Vercel."""
import hmac
import os

from starlette.responses import JSONResponse

from server import mcp


class BearerTokenMiddleware:
    """Protect the public MCP endpoint before it reaches privileged tools."""

    def __init__(self, inner_app):
        self.inner_app = inner_app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.inner_app(scope, receive, send)
            return

        expected = os.getenv("SONIQ_MCP_TOKEN", "")
        if not expected:
            response = JSONResponse(
                {"detail": "MCP authentication is not configured"},
                status_code=503,
            )
            await response(scope, receive, send)
            return

        authorization = next(
            (
                value.decode("latin-1")
                for key, value in scope.get("headers", [])
                if key.lower() == b"authorization"
            ),
            "",
        )
        scheme, separator, supplied = authorization.partition(" ")
        if (
            not separator
            or scheme.lower() != "bearer"
            or not hmac.compare_digest(supplied, expected)
        ):
            response = JSONResponse(
                {"detail": "Bearer token required"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        await self.inner_app(scope, receive, send)


app = BearerTokenMiddleware(mcp.streamable_http_app())
