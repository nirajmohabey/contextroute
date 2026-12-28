"""
Retrieval: hybrid dense+BM25, intent boosts, optional cross-encoder rerank.
"""
import time
from typing import Any, Dict, List, Optional

from config import (
    INTENT_SOURCE_BOOST,
    RETRIEVAL_CONFIG,
    classify_query_intent,
)
from src.utils.logger import contextroute_logger

from .embedding_model import EmbeddingModel
from .fusion import validate_strategy
from .reranker import Reranker
from .vector_store import VectorStore


class RetrievalError(RuntimeError):
    """A search failed before it could return a reliable result set."""


class RetrievalSystem:
    """Coordinates embedding, vector store, and reranking."""

    def __init__(
        self,
        embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        rerank_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
    ):
        self.embedding_model = EmbeddingModel(embedding_model_name)
        dim = self.embedding_model.get_model_info()["embedding_dimension"]
        self.vector_store = VectorStore(dimension=dim)
        self.reranker = Reranker(rerank_model_name)
        self.total_queries = 0
        self.total_retrieval_time = 0.0
        contextroute_logger.logger.info("Retrieval system initialized")

    def classify_query_intent(self, query: str) -> str:
        return classify_query_intent(query)

    def add_documents(self, chunk_dicts: List[Dict[str, Any]]) -> bool:
        try:
            if not chunk_dicts:
                contextroute_logger.logger.warning("No documents provided to add")
                return False
            contents = [c["content"] for c in chunk_dicts]
            embeddings = self.embedding_model.encode_batch(contents)
            self.vector_store.add_documents(chunk_dicts, embeddings)
            contextroute_logger.logger.info(f"Added {len(chunk_dicts)} chunks to vector store")
            return True
        except Exception as e:
            contextroute_logger.logger.error(f"Error adding documents: {e}")
            return False

    def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        use_reranking: Optional[bool] = None,
        rerank_alpha: Optional[float] = None,
        strategy: str = "weighted",
    ) -> List[Dict[str, Any]]:
        start = time.time()
        if strategy != "lexical":
            validate_strategy(strategy)
        if top_k is None:
            top_k = RETRIEVAL_CONFIG["top_k"]
        if use_reranking is None:
            use_reranking = RETRIEVAL_CONFIG.get("use_reranking_default", False)
        alpha = (
            rerank_alpha
            if rerank_alpha is not None
            else RETRIEVAL_CONFIG.get("rerank_alpha", 0.3)
        )

        try:
            intent = classify_query_intent(query)
            boosts = INTENT_SOURCE_BOOST.get(intent, INTENT_SOURCE_BOOST["GENERAL"])

            mult = RETRIEVAL_CONFIG.get("initial_pool_multiplier", 2)
            retrieve_k = max(top_k * mult, top_k)
            if strategy == "lexical":
                initial_results = self.vector_store.search_lexical(query, retrieve_k)
            else:
                initial_results = self.vector_store.search_with_source_boosting(
                    self.embedding_model.encode_single(query), retrieve_k, source_boosts=boosts,
                    query_text=query, default_boost=0.02, strategy=strategy,
                )

            if not initial_results or not use_reranking:
                elapsed = time.time() - start
                self._track(elapsed)
                return initial_results[:top_k]

            rerank_top_k = min(RETRIEVAL_CONFIG["rerank_top_k"], len(initial_results))
            reranked = self.reranker.rerank_with_source_boosts(
                query,
                initial_results,
                rerank_top_k,
                source_boosts=boosts,
                default_boost=0.02,
                alpha=alpha,
            )

            elapsed = time.time() - start
            self._track(elapsed)
            return reranked

        except Exception as e:
            raise RetrievalError("Search unavailable") from e

    def _track(self, elapsed: float) -> None:
        self.total_queries += 1
        self.total_retrieval_time += elapsed

    def search_by_source(
        self, query: str, source_type: str, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        try:
            qe = self.embedding_model.encode_single(query)
            results = self.vector_store.search_by_source(qe, source_type, top_k)
            contextroute_logger.logger.info(f"Found {len(results)} documents from {source_type}")
            return results
        except Exception as e:
            raise RetrievalError("Search unavailable") from e

    def get_contradictions(
        self, query: str, documents: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        contradictions: List[Dict[str, Any]] = []
        try:
            source_groups: Dict[str, List[Dict[str, Any]]] = {}
            for doc in documents:
                st = doc.get("source_type", "unknown")
                source_groups.setdefault(st, []).append(doc)

            if "documentation" not in source_groups:
                return contradictions

            doc_content = " ".join(d["content"] for d in source_groups["documentation"])
            indicators = [
                "should",
                "should not",
                "must",
                "must not",
                "required",
                "not required",
                "recommended",
                "not recommended",
                "supported",
                "not supported",
            ]

            for st, docs in source_groups.items():
                if st == "documentation":
                    continue
                other_content = " ".join(d["content"] for d in docs)
                for indicator in indicators:
                    if indicator in doc_content.lower() and indicator in other_content.lower():
                        contradictions.append(
                            {
                                "type": "keyword_overlap",
                                "query": query,
                                "indicator": indicator,
                                "documentation": source_groups["documentation"][0],
                                "other_source": docs[0],
                                "confidence": 0.7,
                            }
                        )
                        break

            if contradictions:
                contextroute_logger.logger.info(
                    f"Detected {len(contradictions)} potential contradictions"
                )
        except Exception as e:
            contextroute_logger.logger.error(f"Error detecting contradictions: {e}")
        return contradictions

    def get_system_stats(self) -> Dict[str, Any]:
        avg = (
            self.total_retrieval_time / self.total_queries
            if self.total_queries > 0
            else 0.0
        )
        return {
            "total_queries": self.total_queries,
            "total_retrieval_time": self.total_retrieval_time,
            "average_retrieval_time": avg,
            "vector_store_size": self.vector_store.get_document_count(),
            "embedding_model": self.embedding_model.get_model_info(),
            "reranker_model": self.reranker.get_model_info(),
        }

    def reset_system(self) -> None:
        self.vector_store.reset()
        self.total_queries = 0
        self.total_retrieval_time = 0.0
        contextroute_logger.logger.info("Retrieval system reset")
