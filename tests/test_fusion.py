import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from demo.backend.fusion import fuse as portable_fuse
from src.retrieval.fusion import RRF_K, fuse
from src.retrieval.vector_store import VectorStore


class FusionTests(unittest.TestCase):
    def test_lexical_mode_scores_all_passages_by_words_only(self):
        store = VectorStore(dimension=2)
        docs = [{"content": text, "chunk_id": str(i)} for i, text in enumerate(("ethernet cable", "wireless adapter", "ethernet switch"))]
        store.add_documents(docs, np.array([[0., 1.], [1., 0.], [0., 1.]], dtype=np.float32))
        results = store.search_lexical("ethernet", 5)
        self.assertEqual([row["chunk_id"] for row in results], ["0", "2"])
        self.assertEqual([row["lexical_rank"] for row in results], [1, 2])
        self.assertTrue(all(row["bm25_score"] > 0 and row["strategy"] == "lexical" for row in results))
        self.assertEqual(store.search_lexical("unknown", 5), [])

    def test_shared_implementation_stays_in_sync(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(
            (root / "src/retrieval/fusion.py").read_text(),
            (root / "demo/backend/fusion.py").read_text(),
        )

    def test_rrf_ignores_missing_lexical_hits_and_breaks_ties_stably(self):
        dense = np.array([0.8, 0.8, 0.1, 0.01])
        lexical = np.array([0.0, 4.0, 4.0, 0.0])
        rows = fuse(dense, lexical, 4, .65, .35, "rrf")
        self.assertEqual([row["index"] for row in rows], [1, 2, 0, 3])
        self.assertEqual([row["lexical_rank"] for row in rows], [1, 2, None, None])
        for row in rows:
            expected = 1 / (60 + row["dense_rank"])
            if row["lexical_rank"] is not None:
                expected += 1 / (60 + row["lexical_rank"])
            self.assertAlmostEqual(row["rrf_raw"], expected)
            self.assertAlmostEqual(row["fusion_score"], expected * (RRF_K + 1) / 2)
        self.assertEqual(rows, portable_fuse(dense, lexical, 4, .65, .35, "rrf"))
        self.assertEqual(fuse(dense, lexical, 4, .65, .35), fuse(dense, lexical, 4, .65, .35, "weighted"))
        with self.assertRaises(ValueError):
            fuse(dense, lexical, 4, .65, .35, "unknown")

    def test_native_vector_search_matches_portable_rankings_and_boosts(self):
        store = VectorStore(dimension=2)
        types = ["forums", "documentation", "blogs"]
        docs = [{"content": kind, "source_type": kind, "chunk_id": f"sample_{i}"} for i, kind in enumerate(types)]
        store.add_documents(docs, np.array([[1., 0.], [.8, .6], [0., 1.]], dtype=np.float32))
        store._bm25 = Mock()
        lexical = np.array([0., 3., 1.])
        store._bm25.scores.return_value = lexical.tolist()
        store._bm25_dirty = False
        query = np.array([1., 0.], dtype=np.float32)
        cosine = np.asarray(store.embeddings) @ query
        boosts = {"documentation": .14, "forums": .02, "blogs": .02}
        for strategy in ["weighted", "rrf"]:
            with self.subTest(strategy=strategy):
                rows = store.search_with_source_boosting(query, 3, boosts, "sample", strategy=strategy)
                expected = portable_fuse(cosine.astype(np.float64), lexical, 3, .65, .35, strategy)
                expected.sort(key=lambda row: -(row["fusion_score"] + boosts[types[row["index"]]]))
                self.assertEqual([row["chunk_id"] for row in rows], [f'sample_{row["index"]}' for row in expected])
                for row, want in zip(rows, expected):
                    self.assertAlmostEqual(row["fusion_score"], want["fusion_score"])
                    self.assertAlmostEqual(row["weighted_score"], want["fusion_score"] + row["source_boost"])
                    self.assertEqual((row["dense_rank"], row["lexical_rank"]), (want["dense_rank"], want["lexical_rank"]))


if __name__ == "__main__":
    unittest.main()
