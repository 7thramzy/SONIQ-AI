"""ASGI entrypoint for the Vercel-hosted MCP service.

FastMCP exposes its Streamable HTTP transport as an ASGI application.
The service is mounted publicly at /mcp by the root vercel.json.
"""
from server import mcp

app = mcp.streamable_http_app()
