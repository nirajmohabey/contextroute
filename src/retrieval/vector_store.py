"""
Vector store: FAISS dense search + optional BM25 hybrid re-ranking over the full corpus.
"""
import json
import pickle
from pathlib import Path
from typing import Any, Dict, List, Optional

import faiss
import numpy as np

from config import BM25_MAX_DOCUMENTS_SCORED, HYBRID_RETRIEVAL
from .fusion import fuse


class VectorStore:
    """FAISS-based dense index; BM25 built lazily for hybrid mode."""

    def __init__(self, dimension: int = 384):
        self.dimension = dimension
        self.index = faiss.IndexFlatIP(dimension)
        self.documents: List[Dict[str, Any]] = []
        self.embeddings: List[np.ndarray] = []
        self._bm25 = None
        self._bm25_dirty = True

    def add_documents(self, chunks: List[Dict[str, Any]], embeddings: np.ndarray) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Number of chunks and embeddings must match")

        embeddings = np.asarray(embeddings, dtype=np.float32)
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        self.index.add(embeddings)

        for chunk in chunks:
            self.documents.append(
                {
                    "id": chunk.get("id", ""),
                    "content": chunk.get("content", ""),
                    "source_type": chunk.get("source_type", ""),
                    "source_id": chunk.get("source_id", ""),
                    "metadata": chunk.get("metadata", {}),
                    "chunk_index": chunk.get("chunk_index", 0),
                    "filepath": chunk.get("filepath", ""),
                    "source_file": chunk.get("source_file", ""),
                    "chunk_id": chunk.get("chunk_id", ""),
                }
            )
        self.embeddings.extend(list(embeddings))
        self._bm25_dirty = True

    def _ensure_bm25(self) -> None:
        if not self._bm25_dirty and self._bm25 is not None:
            return
        from .bm25 import BM25Index

        texts = [d.get("content", "") for d in self.documents]
        self._bm25 = BM25Index(texts)
        self._bm25_dirty = False

    def search(self, query_embedding: np.ndarray, top_k: int = 10) -> List[Dict[str, Any]]:
        if self.index.ntotal == 0:
            return []

        q = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
        q = q / (np.linalg.norm(q) + 1e-12)
        q = q.reshape(1, -1)

        scores, indices = self.index.search(q, min(top_k, self.index.ntotal))
        results: List[Dict[str, Any]] = []
        for rank, (score, idx) in enumerate(zip(scores[0], indices[0])):
            if idx < 0:
                continue
            doc = self.documents[idx].copy()
            doc["similarity_score"] = float(score)
            doc["rank"] = rank
            results.append(doc)
        return results

    def search_lexical(self, query_text: str, top_k: int) -> List[Dict[str, Any]]:
        self._ensure_bm25()
        return [{**self.documents[pos], "strategy": "lexical", "rank": rank,
                 "lexical_rank": rank + 1, "bm25_score": score, "weighted_score": score}
                for rank, (pos, score) in enumerate(self._bm25.ranked(query_text, top_k))]

    def search_hybrid(
        self,
        query_embedding: np.ndarray,
        query_text: str,
        top_k: int,
        dense_weight: float,
        bm25_weight: float,
        strategy: str = "weighted",
    ) -> List[Dict[str, Any]]:
        """Fuse dense cosine and BM25 scores before intent source boosts."""
        self._ensure_bm25()
        n = len(self.documents)
        if n == 0:
            return []

        q = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
        q = q / (np.linalg.norm(q) + 1e-12)
        emb_matrix = np.asarray(self.embeddings, dtype=np.float32)
        # Embeddings are normalized in add_documents; this vectorized dot avoids per-item Python loops.
        dense = np.dot(emb_matrix, q).astype(np.float64, copy=False)

        cap = int(BM25_MAX_DOCUMENTS_SCORED) if BM25_MAX_DOCUMENTS_SCORED else 0
        if cap > 0 and n > cap:
            top_idx = np.argsort(-dense, kind="stable")[:cap]
            top_list = [int(i) for i in top_idx]
            bm25_vals = self._bm25.scores_for_indices(query_text, top_list)
            bm25 = np.zeros(n, dtype=np.float64)
            for idx, val in zip(top_list, bm25_vals):
                bm25[idx] = float(val)
        else:
            bm25 = np.array(self._bm25.scores(query_text), dtype=np.float64)

        results: List[Dict[str, Any]] = []
        for rank, row in enumerate(fuse(dense, bm25, top_k, dense_weight, bm25_weight, strategy)):
            i = row.pop("index")
            doc = self.documents[i].copy()
            doc.update(row)
            doc["strategy"] = strategy
            doc["similarity_score"] = float(dense[i])
            doc["bm25_score"] = float(bm25[i])
            doc["hybrid_retrieval_score"] = row["fusion_score"]
            doc["rank"] = rank
            results.append(doc)
        return results

    def search_with_source_boosting(
        self,
        query_embedding: np.ndarray,
        retrieve_k: int,
        source_boosts: Dict[str, float],
        query_text: str = "",
        default_boost: float = 0.02,
        strategy: str = "weighted",
    ) -> List[Dict[str, Any]]:
        hy = HYBRID_RETRIEVAL
        if hy.get("enabled") and query_text.strip():
            initial = self.search_hybrid(
                query_embedding,
                query_text,
                retrieve_k,
                float(hy.get("dense_weight", 0.65)),
                float(hy.get("bm25_weight", 0.35)),
                strategy,
            )
        else:
            initial = self.search(query_embedding, retrieve_k)

        weighted: List[Dict[str, Any]] = []
        for result in initial:
            st = result.get("source_type", "") or "unknown"
            boost = source_boosts.get(st, default_boost)
            base = float(
                result.get("hybrid_retrieval_score", result.get("similarity_score", 0.0))
            )
            result["source_boost"] = boost
            result["weighted_score"] = base + boost
            weighted.append(result)
        weighted.sort(key=lambda x: x["weighted_score"], reverse=True)
        return weighted

    def search_by_source(
        self, query_embedding: np.ndarray, source_type: str, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        q = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
        q = q / (np.linalg.norm(q) + 1e-12)
        scored: List[tuple] = []
        for i, doc in enumerate(self.documents):
            if doc.get("source_type") != source_type:
                continue
            emb = np.asarray(self.embeddings[i], dtype=np.float32).reshape(-1)
            emb = emb / (np.linalg.norm(emb) + 1e-12)
            score = float(np.dot(q, emb))
            scored.append((score, i))
        scored.sort(key=lambda x: x[0], reverse=True)
        out: List[Dict[str, Any]] = []
        for rank, (score, idx) in enumerate(scored[:top_k]):
            d = self.documents[idx].copy()
            d["similarity_score"] = score
            d["rank"] = rank
            out.append(d)
        return out

    def get_document_by_id(self, doc_id: str) -> Optional[Dict[str, Any]]:
        for doc in self.documents:
            if doc["id"] == doc_id:
                return doc
        return None

    def get_documents_by_source(self, source_type: str) -> List[Dict[str, Any]]:
        return [d for d in self.documents if d.get("source_type") == source_type]

    def get_document_count(self) -> int:
        return len(self.documents)

    def get_statistics(self) -> Dict[str, Any]:
        source_counts: Dict[str, int] = {}
        for doc in self.documents:
            st = doc.get("source_type", "unknown")
            source_counts[st] = source_counts.get(st, 0) + 1
        return {
            "total_documents": len(self.documents),
            "index_size": self.index.ntotal,
            "dimension": self.dimension,
            "source_counts": source_counts,
        }

    def save(self, filepath: Path) -> None:
        filepath.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(filepath / "index.faiss"))
        with open(filepath / "documents.pkl", "wb") as f:
            pickle.dump(self.documents, f)
        with open(filepath / "embeddings.pkl", "wb") as f:
            pickle.dump(self.embeddings, f)
        config = {"dimension": self.dimension}
        with open(filepath / "config.json", "w") as f:
            json.dump(config, f, indent=2)

    def load(self, filepath: Path) -> None:
        self.index = faiss.read_index(str(filepath / "index.faiss"))
        with open(filepath / "documents.pkl", "rb") as f:
            self.documents = pickle.load(f)
        with open(filepath / "embeddings.pkl", "rb") as f:
            self.embeddings = pickle.load(f)
        with open(filepath / "config.json", "r") as f:
            cfg = json.load(f)
            self.dimension = cfg["dimension"]
        self._bm25_dirty = True

    def clear(self) -> None:
        self.index = faiss.IndexFlatIP(self.dimension)
        self.documents = []
        self.embeddings = []
        self._bm25 = None
        self._bm25_dirty = True

    def reset(self) -> None:
        self.clear()
