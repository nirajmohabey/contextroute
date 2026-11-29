"""Run with python demo/tools/test_search.py after installing demo/requirements.txt."""
import hashlib
import http.client
import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEMO))

from api.query import handler  # noqa: E402
from backend.search import ASSETS, load_index, search, validate_query  # noqa: E402


class SearchTests(unittest.TestCase):
    def test_model_and_index(self):
        expected = {
            "encoder.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
            "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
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

    def test_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            for method, ctype, body, expected in [
                ("POST", "application/json", '{"query":"Epic is not syncing"}', 200),
                ("GET", "application/json", "", 405),
                ("POST", "text/plain", "text", 415),
                ("POST", "application/json", "{", 400),
                ("POST", "application/json", "{}", 400),
                ("POST", "application/json", "x" * 8193, 413),
            ]:
                with self.subTest(method=method, expected=expected):
                    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    try:
                        conn.request(method, "/api/query", body, {"Content-Type": ctype})
                        response = conn.getresponse()
                        self.assertEqual(response.status, expected)
                        payload = json.loads(response.read())
                        self.assertIn("results" if expected == 200 else "error", payload)
                    finally:
                        conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
