"""Local container entry point for the same HTTP, MCP and static routes as Vercel."""
from pathlib import Path

from starlette.staticfiles import StaticFiles

from api.mcp import app as mcp
from api.query import app as query

files = StaticFiles(directory=Path(__file__).with_name("public"), html=True)


async def app(scope, receive, send):
    path = scope.get("path", "")
    if scope["type"] == "lifespan" or path == "/api/mcp":
        await mcp(scope, receive, send)
    elif path == "/api/query":
        await query(scope, receive, send)
    else:
        if path.rstrip("/") == "/retrieval":
            scope = {**scope, "path": "/retrieval.html"}
        await files(scope, receive, send)
