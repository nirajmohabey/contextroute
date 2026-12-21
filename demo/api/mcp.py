"""Public, read-only agent interface to the same engine as the playground."""
import os
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field

from backend.search import get_passage as lookup_passage
from backend.admission import WorkLimit
from backend.search import search, validate_query


server = MCPServer(
    "ContextRoute", version="2.0.0", subscriptions=False,
    instructions="Search the fictional technical support corpus. Quote the cited passage if relevant.",
)
read_only = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


@server.tool(annotations=read_only)
def search_support(query: Annotated[str, Field(min_length=1, max_length=500)],
                   strategy: Literal["weighted", "rrf", "lexical"] = "weighted") -> dict[str, Any]:
    """Find supporting passages for a question, with scores, source IDs and a cited excerpt when available."""
    try:
        question = validate_query({"query": query})
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    return search(question, strategy=strategy)


@server.tool(annotations=read_only)
def get_passage(chunk_id: Annotated[str, Field(min_length=1, max_length=180)],
                corpus_version: Annotated[str, Field(pattern="^[a-f0-9]{64}$")] | None = None) -> dict[str, Any]:
    """Read a passage by ID. Pass the search result's corpus_version to require the same revision."""
    passage = lookup_passage(chunk_id, corpus_version)
    if passage is None:
        raise ToolError("This passage ID or corpus version is unavailable.")
    return passage


public_hosts = {"contextroute.vercel.app"}
for key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    if host := os.environ.get(key):
        public_hosts.add(host)
app = server.streamable_http_app(
    streamable_http_path="/api/mcp", json_response=True, stateless_http=True, max_request_body_size=16384,
    transport_security=TransportSecuritySettings(
        allowed_hosts=[*sorted(public_hosts), "127.0.0.1:*", "localhost:*"],
        allowed_origins=[*["https://" + host for host in sorted(public_hosts)], "http://127.0.0.1:*", "http://localhost:*"],
    ),
)
app.add_middleware(WorkLimit)
