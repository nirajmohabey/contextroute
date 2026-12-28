"""Offline failures through retrieval, the pipeline and the HTTP endpoint."""
import asyncio
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
from src.pipeline import ContextRouteRAG
from src.retrieval import RetrievalError

QUESTION = "Where is the guide?"
PRIVATE_DETAIL = "private-provider-detail"


class QueryFailureTest(unittest.TestCase):
    def setUp(self):
        with (
            patch("src.retrieval.retrieval_system.EmbeddingModel") as embedding,
            patch("src.retrieval.retrieval_system.Reranker"),
            patch("src.pipeline.LLMClient"),
        ):
            embedding.return_value.get_model_info.return_value = {"embedding_dimension": 2}
            embedding.return_value.encode_single.return_value = [1.0, 0.0]
            self.rag = ContextRouteRAG()
        self.rag.is_initialized = True
        self.retrieval = self.rag.retrieval_system
        self.store = self.retrieval.vector_store

    def add_passage(self):
        self.store.add_documents(
            [{"source_type": "documentation", "content": "A guide."}], [[1.0, 0.0]]
        )
        self.rag.total_documents = 1

    def post_query(self):
        # Avoid lifespan startup, which would initialize the real models.
        with patch.object(api, "_rag", self.rag), patch.object(api, "_rate_limiter"):
            client = TestClient(api.app)
            self.addCleanup(client.close)
            return client.post("/query", json={"query": QUESTION})

    def assert_http_error(self, status, code):
        response = self.post_query()
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.json()["error"], code)
        self.assertNotIn(PRIVATE_DETAIL, response.text)

    def test_embedding_failure_in_both_search_paths(self):
        self.retrieval.embedding_model.encode_single.side_effect = RuntimeError(PRIVATE_DETAIL)
        with self.assertRaises(RetrievalError):
            self.retrieval.search(QUESTION)
        with self.assertRaises(RetrievalError):
            self.retrieval.search_by_source(QUESTION, "documentation")

    def test_index_failure_in_both_search_paths(self):
        for method, args in (
            ("search_with_source_boosting", {}),
            ("search_lexical", {"strategy": "lexical"}),
            ("search_by_source", {"source_type": "documentation"}),
        ):
            search = self.retrieval.search_by_source if "source_type" in args else self.retrieval.search
            with self.subTest(method=method), patch.object(
                self.store, method, side_effect=RuntimeError(PRIVATE_DETAIL)
            ) as index:
                with self.assertRaises(RetrievalError):
                    search(QUESTION, **args)
                index.assert_called_once()

    def test_reranker_failure(self):
        self.add_passage()
        rerank = self.retrieval.reranker.rerank_with_source_boosts
        rerank.side_effect = RuntimeError(PRIVATE_DETAIL)
        with self.assertRaises(RetrievalError):
            self.retrieval.search(QUESTION, use_reranking=True)
        rerank.assert_called_once()

    def test_retrieval_unavailable_is_not_an_empty_result(self):
        self.retrieval.embedding_model.encode_single.side_effect = RuntimeError(PRIVATE_DETAIL)
        result = self.rag.query(QUESTION, verbose=False)
        self.assertEqual(result["error"], "retrieval_unavailable")
        self.assertNotIn(PRIVATE_DETAIL, str(result))
        self.assert_http_error(503, "retrieval_unavailable")
        self.rag.llm_client.generate_response.assert_not_called()

    def test_empty_index_is_a_successful_query(self):
        self.assertEqual(self.retrieval.search_by_source(QUESTION, "documentation"), [])
        result = self.rag.query(QUESTION, verbose=False)
        self.assertIsNone(result.get("error"))
        self.assertEqual(result["retrieved_documents"], [])
        response = self.post_query()
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json().get("error"))
        self.assertEqual(response.json()["retrieved_documents"], [])
        self.rag.llm_client.generate_response.assert_not_called()

    def test_index_timeout_then_clean_recovery(self):
        encode = self.retrieval.embedding_model.encode_single
        encode.side_effect = TimeoutError(PRIVATE_DETAIL)
        self.assert_http_error(504, "timeout")
        encode.side_effect = None
        response = self.post_query()
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json().get("error"))

    def test_generation_failure_cannot_be_returned_as_an_answer(self):
        self.add_passage()
        self.rag.llm_client.generate_response.return_value = {
            "error": PRIVATE_DETAIL, "response": "Unavailable", "sources_used": []
        }
        self.assert_http_error(500, "query_failed")
        self.rag.llm_client.generate_response.assert_called_once()

    def test_api_timeout(self):
        async def slow_worker(*args, **kwargs):
            await asyncio.sleep(0.25)
            raise RuntimeError(PRIVATE_DETAIL)

        with patch("api.API_QUERY_TIMEOUT_SECONDS", 0.01), patch("api.asyncio.to_thread", slow_worker):
            self.assert_http_error(504, "timeout")

    def test_unexpected_pipeline_error(self):
        self.add_passage()
        self.rag.llm_client.generate_response.side_effect = RuntimeError(PRIVATE_DETAIL)
        self.assert_http_error(500, "query_failed")
        self.rag.llm_client.generate_response.assert_called_once()

    def test_unexpected_worker_error(self):
        with patch("api.asyncio.to_thread", side_effect=RuntimeError(PRIVATE_DETAIL)):
            self.assert_http_error(500, "query_failed")


if __name__ == "__main__":
    unittest.main()
