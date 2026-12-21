"""Search and citation lookup shared by the public deployment and Docker."""
import json

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend.search import get_passage, search, validate_query, validate_strategy
from backend.admission import WorkLimit


def respond(data, status=200, headers=None):
    return JSONResponse(data, status_code=status, headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", **(headers or {}),
    })


async def query(request: Request):
    if request.method in {"GET", "HEAD"}:
        chunk_id = request.query_params.get("chunk_id")
        if chunk_id is None:
            return respond({"error": "Send your question with POST, or supply a passage ID."}, 405, {"Allow": "POST"})
        version = request.query_params.get("corpus_version")
        if not 1 <= len(chunk_id) <= 180 or (version is not None and len(version) != 64):
            return respond({"error": "Invalid passage ID or corpus version."}, 400)
        passage = get_passage(chunk_id, version)
        if passage is None:
            return respond({"error": "Passage unavailable in the requested corpus version."}, 404)
        return respond(passage)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return respond({"error": "Send a JSON request."}, 415)
    raw = bytearray()
    async for part in request.stream():
        if len(raw) + len(part) > 8192:
            return respond({"error": "Request is too large."}, 413)
        raw.extend(part)
    try:
        payload = json.loads(raw.decode("utf-8"))
        question = validate_query(payload)
        strategy = validate_strategy(payload.get("strategy", "weighted"))
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        return respond({"error": "Enter a valid JSON question."}, 400)
    except ValueError as exc:
        return respond({"error": str(exc)}, 400)
    return respond(await run_in_threadpool(search, question, strategy))


app = Starlette(routes=[Route("/{path:path}", query, methods=["GET", "POST"])])
app.add_middleware(WorkLimit)
