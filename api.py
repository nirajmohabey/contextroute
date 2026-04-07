#!/usr/bin/env python3
"""
HTTP surface: POST /query, GET /health.

  uvicorn api:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.pipeline import ContextRouteRAG

_rag: Optional[ContextRouteRAG] = None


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


def _summarize_docs(docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for d in docs:
        out.append(
            {
                "source_file": d.get("source_file"),
                "source_type": d.get("source_type"),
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


@app.post("/query")
def post_query(body: QueryRequest) -> Dict[str, Any]:
    if _rag is None:
        raise HTTPException(status_code=503, detail="RAG not initialized")
    result = _rag.query(body.query.strip(), verbose=False)
    if result.get("error") and not result.get("response"):
        raise HTTPException(status_code=500, detail=result.get("error", "unknown"))
    return {
        "response": result.get("response", ""),
        "query_intent": result.get("query_intent"),
        "sources_used": result.get("sources_used", []),
        "processing_time": result.get("processing_time"),
        "model_used": result.get("model_used"),
        "total_documents": result.get("total_documents"),
        "retrieved_documents": _summarize_docs(result.get("retrieved_documents") or []),
        "contradictions_count": len(result.get("contradictions") or []),
        "error": result.get("error"),
    }


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok" if _rag and _rag.is_initialized else "not_ready"}
