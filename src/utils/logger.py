"""
Console logging (startup/errors) + one JSONL trace per query (audit / debugging).
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger

from config import LOGS_DIR, PIPELINE_TRACE_LOG


class ContextRouteLogger:
    """Stdout for operational messages; pipeline_trace.jsonl for query-level audit."""

    def __init__(self) -> None:
        self.logger = logger
        logger.remove()
        logger.add(
            sys.stdout,
            level="INFO",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}",
            colorize=True,
        )

    def log_pipeline_trace(
        self,
        query: str,
        intent: str,
        retrieved_documents: List[Dict[str, Any]],
        answer: str,
        latency_seconds: float,
        user_id: str = "anonymous",
        model_used: Optional[str] = None,
    ) -> None:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        rows: List[Dict[str, Any]] = []
        for i, doc in enumerate(retrieved_documents):
            rows.append(
                {
                    "rank": i,
                    "source_file": doc.get("source_file")
                    or Path(doc.get("filepath", "")).name,
                    "source_type": doc.get("source_type"),
                    "chunk_id": doc.get("chunk_id"),
                    "dense_rank": doc.get("dense_rank"),
                    "lexical_rank": doc.get("lexical_rank"),
                    "fusion_score": doc.get("fusion_score"),
                    "rrf_raw": doc.get("rrf_raw"),
                    "source_boost": doc.get("source_boost"),
                    "similarity_score": doc.get("similarity_score"),
                    "bm25_score": doc.get("bm25_score"),
                    "hybrid_retrieval_score": doc.get("hybrid_retrieval_score"),
                    "weighted_score": doc.get("weighted_score"),
                    "rerank_score": doc.get("rerank_score"),
                    "hybrid_score": doc.get("hybrid_score"),
                    "final_rerank_score": doc.get("final_rerank_score"),
                    "content_preview": (doc.get("content") or "")[:400],
                }
            )
        entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "user_id": user_id,
            "query": query,
            "intent": intent,
            "strategy": retrieved_documents[0].get("strategy") if retrieved_documents else None,
            "latency_seconds": round(latency_seconds, 4),
            "model_used": model_used,
            "retrieved": rows,
            "answer": answer,
        }
        with open(PIPELINE_TRACE_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


contextroute_logger = ContextRouteLogger()
