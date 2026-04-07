"""
Cross-encoder reranking. Pool-wise min-max normalization aligns CE vs retrieval scales.
"""
from typing import Any, Dict, List

import numpy as np
import torch
from sentence_transformers import CrossEncoder


def _minmax_norm(values: List[float]) -> np.ndarray:
    a = np.array(values, dtype=np.float64)
    if a.size == 0:
        return a
    lo, hi = float(a.min()), float(a.max())
    if hi - lo < 1e-12:
        return np.ones_like(a) * 0.5
    return (a - lo) / (hi - lo)


class Reranker:
    """Cross-encoder reranking for improved relevance."""

    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self.model_name = model_name
        self.model = CrossEncoder(model_name)
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

    def rerank(
        self, query: str, documents: List[Dict[str, Any]], top_k: int = 5
    ) -> List[Dict[str, Any]]:
        if not documents:
            return []
        pairs = [[query, d.get("content", "")] for d in documents]
        scores = self.model.predict(pairs)
        reranked: List[Dict[str, Any]] = []
        for doc, score in zip(documents, scores):
            d = doc.copy()
            d["rerank_score"] = float(score)
            reranked.append(d)
        reranked.sort(key=lambda x: x["rerank_score"], reverse=True)
        return reranked[:top_k]

    def rerank_with_hybrid_scoring(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5,
        alpha: float = 0.3,
    ) -> List[Dict[str, Any]]:
        if not documents:
            return []
        full = self.rerank(query, documents, len(documents))
        rr_raw = [float(d["rerank_score"]) for d in full]
        ret_raw = [
            float(d.get("hybrid_retrieval_score", d.get("similarity_score", 0.0)))
            for d in full
        ]
        rr_n = _minmax_norm(rr_raw)
        ret_n = _minmax_norm(ret_raw)
        for doc, rn, tn in zip(full, rr_n, ret_n):
            doc["hybrid_score"] = float(alpha * rn + (1.0 - alpha) * tn)
        full.sort(key=lambda x: x["hybrid_score"], reverse=True)
        return full[:top_k]

    def rerank_with_source_boosts(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5,
        source_boosts: Dict[str, float] = None,
        default_boost: float = 0.02,
        alpha: float = 0.3,
    ) -> List[Dict[str, Any]]:
        if not documents:
            return []
        source_boosts = source_boosts or {}
        hybrid = self.rerank_with_hybrid_scoring(query, documents, len(documents), alpha=alpha)
        for doc in hybrid:
            st = doc.get("source_type", "") or "unknown"
            boost = source_boosts.get(st, default_boost)
            doc["source_boost"] = boost
            doc["final_rerank_score"] = float(doc["hybrid_score"]) + boost
        hybrid.sort(key=lambda x: x["final_rerank_score"], reverse=True)
        return hybrid[:top_k]

    def get_model_info(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "device": self.device,
            "model_type": "cross-encoder",
        }
