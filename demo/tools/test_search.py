"""Run with python demo/tools/test_search.py after installing demo/requirements.txt."""
import hashlib
import json
import sys
import unittest
from unittest.mock import AsyncMock, patch
from starlette.testclient import TestClient
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEMO))

from api.query import app  # noqa: E402
from backend.search import ASSETS, get_passage, load_index, search, validate_query  # noqa: E402


class SearchTests(unittest.TestCase):
    def test_topics_match_whole_words(self):
        from backend.intent import classify_query_intent
        for query, topic in {
            "export graphics": "GENERAL", "run it async": "GENERAL", "feature flag": "GENERAL",
            "phone number prefix": "GENERAL", "unit conversion": "GENERAL",
            "Is PHI encrypted at rest?": "COMPLIANCE", "privacy policies": "COMPLIANCE",
            "I get errors": "TROUBLESHOOTING", "how was this fixed": "TROUBLESHOOTING", "it is laggy": "TROUBLESHOOTING",
            "syncing notes": "TROUBLESHOOTING", "what\u2019s new": "FEATURE", "updated in v3.2": "FEATURE",
        }.items():
            with self.subTest(query=query):
                self.assertEqual(classify_query_intent(query), topic)

    def test_shared_admission_and_release(self):
        from api.mcp import app as mcp
        from backend.admission import Quota
        shared = Quota()
        with patch('backend.admission.quota', shared), patch('backend.admission.shared_allow', new_callable=AsyncMock) as allow:
            allow.return_value = False
            for api, path in [(app, "/api/query"), (mcp, "/api/mcp")]:
                response = TestClient(api).post(path, json={})
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.headers["Retry-After"], "60")
            allow.side_effect = ValueError("offline")
            self.assertEqual(TestClient(app).post("/api/query", json={}).status_code, 503)
            self.assertTrue(shared.slots.acquire(False))
            self.assertTrue(shared.slots.acquire(False))
            self.assertEqual(TestClient(app).post("/api/query", json={}).status_code, 429)
            self.assertEqual(allow.await_count, 3)

    def test_local_budget_resets_and_is_bounded(self):
        from backend.admission import Quota
        quota = Quota()
        with patch('backend.admission.time.monotonic', return_value=60) as clock:
            for client in range(4):
                self.assertTrue(all(quota.allow(client) for _ in range(30)))
                self.assertFalse(quota.allow(client))
            self.assertFalse(quota.allow(5))
            clock.return_value = 120
            self.assertTrue(quota.allow(5))

    def test_model_and_index(self):
        expected = {
            "encoder.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
            "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
            "relevance.onnx": "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
            "relevance-tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        }
        for filename, digest in expected.items():
            self.assertEqual(hashlib.sha256((ASSETS / filename).read_bytes()).hexdigest(), digest)
        index, vectors, *_ = load_index()
        self.assertEqual(vectors.shape, (257, 384))
        self.assertEqual(len({row["file"] for row in index["chunks"]}), 9)

    def test_gold_set(self):
        gold = json.loads((DEMO.parent / "evaluation" / "gold_set.json").read_text())["items"]
        reciprocal = 0
        for case in gold:
            with self.subTest(query=case["query"]):
                response = search(case["query"])
                self.assertEqual(response["intent"], case["expected_intent"])
                self.assertEqual(response["mode"], "hybrid")
                results = response["results"]
                ranks = [i for i, row in enumerate(results, 1) if row["file"] in case["expected_source_files"]]
                self.assertTrue(ranks)
                reciprocal += 1 / ranks[0]
                self.assertEqual(results, sorted(results, key=lambda row: -row["score"]))
                for row in results:
                    self.assertAlmostEqual(row["score"], 0.65 * row["dense"] + 0.35 * row["bm25"] + row["boost"])
        self.assertGreaterEqual(reciprocal / len(gold), 0.90)
        print(f"Gold set: {len(gold)} questions, MRR {reciprocal / len(gold):.4f}")

    def test_free_text_and_empty_states(self):
        self.assertEqual(search("Please show the /v1/ehr/status route")["results"][0]["file"], "api_reference.md")
        self.assertEqual(search("What is the capital of France?")["results"], [])
        self.assertEqual(search("zzqxzzqx")["results"], [])
        for payload in [{}, [], {"query": None}, {"query": "   "}, {"query": "!"}, {"query": "a" * 501}]:
            with self.assertRaises(ValueError):
                validate_query(payload)

    def test_rank_strategies_and_citations(self):
        index, *_ = load_index()
        ids = [chunk["chunk_id"] for chunk in index["chunks"]]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertIsNone(get_passage("unknown-passage"))
        query = "Where do I find the current transcription endpoints?"
        default = search(query)
        self.assertEqual(default["strategy"], "weighted")
        self.assertEqual(default["results"], search(query, "weighted")["results"])
        for strategy in ["weighted", "rrf"]:
            response = search(query, strategy)
            self.assertEqual(response["strategy"], strategy)
            self.assertTrue(response["results"])
            for row in response["results"]:
                cited = get_passage(row["chunk_id"])
                self.assertEqual(cited["text"], row["text"])
                self.assertGreaterEqual(row["dense_rank"], 1)
                self.assertAlmostEqual(row["score"], row["fusion_score"] + row["boost"])
                if strategy == "rrf":
                    raw = 1 / (60 + row["dense_rank"])
                    if row["lexical_rank"] is not None:
                        raw += 1 / (60 + row["lexical_rank"])
                    self.assertAlmostEqual(row["rrf_raw"], raw)
                    self.assertAlmostEqual(row["fusion_score"], raw * 61 / 2)

    def test_answer_selection_keeps_original_citation_rank(self):
        for strategy in ["weighted", "rrf"]:
            with self.subTest(strategy=strategy):
                data = search("Rate limits on the API", strategy)
                self.assertTrue(data["answer_gate"]["accepted"])
                self.assertGreaterEqual(data["answer_gate"]["best_logit"], data["answer_gate"]["threshold"])
                answer = data["answer"]
                evidence = data["results"][answer["rank"] - 1]
                self.assertEqual(answer["citation_id"], evidence["chunk_id"])
                self.assertIn(answer["text"], evidence["text"])
                self.assertEqual(answer["file"], "api_reference.md")
                for quota in ["100 requests/hour", "1,000 requests/hour", "10,000 requests/hour"]:
                    self.assertIn(quota, answer["text"])
        empty = search("zzqxzzqx")
        self.assertIsNone(empty["answer"])
        self.assertEqual(empty["answer_gate"], {"threshold": 0.10, "best_logit": None, "accepted": False})

    def test_http(self):
        with TestClient(app) as client:
            for method, ctype, body, expected in [
                ("POST", "application/json", '{"query":"Epic is not syncing"}', 200),
                ("POST", "application/json", '{"query":"Epic is not syncing","strategy":"rrf"}', 200),
                ("POST", "application/json", '{"query":"Epic is not syncing","strategy":"other"}', 400),
                ("GET", "application/json", "", 405),
                ("POST", "text/plain", "text", 415),
                ("POST", "application/json", "{", 400),
                ("POST", "application/json", "{}", 400),
                ("POST", "application/json", "x" * 8193, 413),
            ]:
                with self.subTest(method=method, expected=expected):
                    response = client.request(method, "/api/query", content=body, headers={"Content-Type": ctype})
                    self.assertEqual(response.status_code, expected)
                    self.assertIn("results" if expected == 200 else "error", response.json())


if __name__ == "__main__":
    unittest.main()
