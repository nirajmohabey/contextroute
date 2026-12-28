#!/usr/bin/env python3
"""
HTTP surface: POST /query, GET /health.

  uvicorn api:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import asyncio
import sys
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from config import (
    API_MAX_SESSIONS,
    API_QUERY_TIMEOUT_SECONDS,
    API_RATE_LIMIT_MAX_IPS,
    API_RATE_LIMIT_PER_MINUTE,
    API_RATE_LIMIT_WINDOW_SECONDS,
)
from src.pipeline import ContextRouteRAG
from src.utils.bounded_session_store import BoundedSessionStore
from src.utils.rate_limit import BoundedIPRateLimiter

_rag: Optional[ContextRouteRAG] = None
_session_store = BoundedSessionStore(max_sessions=API_MAX_SESSIONS)
_rate_limiter = BoundedIPRateLimiter(
    max_requests_per_minute=API_RATE_LIMIT_PER_MINUTE,
    window_seconds=API_RATE_LIMIT_WINDOW_SECONDS,
    max_tracked_ips=API_RATE_LIMIT_MAX_IPS,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _rag
    _rag = ContextRouteRAG()
    if not _rag.initialize():
        raise RuntimeError("ContextRouteRAG failed to initialize (check data/)")
    yield
    _rag = None


app = FastAPI(title="ContextRoute API", version="2.1.0", lifespan=lifespan)


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=8000)
    strategy: Literal["weighted", "rrf", "lexical"] = "weighted"


def _summarize_docs(docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for d in docs:
        out.append(
            {
                "source_file": d.get("source_file"),
                "source_type": d.get("source_type"),
                "chunk_id": d.get("chunk_id"),
                "dense_rank": d.get("dense_rank"),
                "lexical_rank": d.get("lexical_rank"),
                "fusion_score": d.get("fusion_score"),
                "rrf_raw": d.get("rrf_raw"),
                "source_boost": d.get("source_boost"),
                "weighted_score": d.get("weighted_score"),
                "similarity_score": d.get("similarity_score"),
                "bm25_score": d.get("bm25_score"),
                "hybrid_retrieval_score": d.get("hybrid_retrieval_score"),
                "rerank_score": d.get("rerank_score"),
                "hybrid_score": d.get("hybrid_score"),
                "final_rerank_score": d.get("final_rerank_score"),
                "content_preview": (d.get("content") or "")[:600],
            }
        )
    return out


def _client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _failure(code: str) -> JSONResponse:
    status, message = {
        "timeout": (504, "The query timed out. Please try again."),
        "retrieval_unavailable": (503, "Search is temporarily unavailable. Please try again later."),
        "query_failed": (500, "The query could not be processed."),
    }[code]
    return JSONResponse(status_code=status, content={"error": code, "response": message})


@app.post("/query")
async def post_query(body: QueryRequest, request: Request) -> Any:
    if _rag is None:
        return _failure("retrieval_unavailable")

    ip = _client_ip(request)
    if not _rate_limiter.allow(ip):
        return JSONResponse(status_code=429, content={"error": "rate limit exceeded"})

    sid = request.headers.get("X-Session-ID")
    if sid:
        _session_store.touch(sid)

    try:
        if API_QUERY_TIMEOUT_SECONDS and API_QUERY_TIMEOUT_SECONDS > 0:
            result = await asyncio.wait_for(
                asyncio.to_thread(
                    _rag.query,
                    body.query.strip(),
                    "anonymous",
                    False,
                    strategy=body.strategy,
                ),
                timeout=float(API_QUERY_TIMEOUT_SECONDS),
            )
        else:
            result = await asyncio.to_thread(
                _rag.query,
                body.query.strip(),
                "anonymous",
                False,
                strategy=body.strategy,
            )
    except asyncio.TimeoutError:
        return _failure("timeout")
    except Exception as exc:
        logging.error("Query worker failed (%s)", type(exc).__name__)
        return _failure("query_failed")

    if result.get("error"):
        code = result["error"]
        return _failure(code if code in ("timeout", "retrieval_unavailable") else "query_failed")
    try:
        return {
            "response": result.get("response", ""),
            "query_intent": result.get("query_intent"),
            "strategy": body.strategy,
            "sources_used": result.get("sources_used", []),
            "processing_time": result.get("processing_time"),
            "model_used": result.get("model_used"),
            "total_documents": result.get("total_documents"),
            "retrieved_documents": _summarize_docs(result.get("retrieved_documents") or []),
            "contradictions_count": len(result.get("contradictions") or []),
            "error": result.get("error"),
        }
    except Exception as exc:
        logging.error("Query formatting failed (%s)", type(exc).__name__)
        return _failure("query_failed")


@app.get("/health")
def health() -> Dict[str, Any]:
    if not _rag or not _rag.is_initialized:
        return {
            "status": "not_ready",
            "vector_store_loaded": False,
            "model_loaded": False,
            "ready": False,
        }
    n = _rag.retrieval_system.vector_store.get_document_count()
    return {
        "status": "ok",
        "vector_store_loaded": n > 0,
        "model_loaded": True,
        "ready": True,
    }
