"""Exercise a changed support policy and a withdrawn source across index releases."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "demo"))
from backend import corpus
from backend.search import lexical_index, lexical_results, search


def clear_snapshot():
    for function in (corpus.load_corpus, corpus.corpus_rows, corpus.corpus_version, lexical_index):
        function.cache_clear()


class CorpusRevisionTest(unittest.TestCase):
    def test_changed_and_withdrawn_passages_cannot_be_read_as_current(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(corpus, "ASSETS", Path(tmp)):
            self.addCleanup(clear_snapshot)
            path = Path(tmp) / "index.json"
            old = [
                {"chunk_id": "quota/1", "file": "policy.md", "type": "documentation", "text": "The cobalt quota is ten."},
                {"chunk_id": "old/2", "file": "obsolete.md", "type": "blog", "text": "Deprecated cobalt quota: twenty."},
            ]
            path.write_text(json.dumps({"chunks": old}), encoding="utf-8")
            clear_snapshot()
            previous = corpus.corpus_version()
            self.assertEqual(len(lexical_results("cobalt")), 2)
            self.assertEqual(corpus.get_passage("old/2", previous)["text"], old[1]["text"])

            changed = [{**old[0], "text": "The cobalt quota is thirty."}]
            path.write_text(json.dumps({"chunks": changed}), encoding="utf-8")
            clear_snapshot()  # A new process loads a newly built immutable index.
            current = corpus.corpus_version()
            self.assertNotEqual(previous, current)
            self.assertIsNone(corpus.get_passage("quota/1", previous))
            self.assertIsNone(corpus.get_passage("old/2", current))
            self.assertEqual(lexical_results("twenty"), [])
            self.assertEqual([row["text"] for row in lexical_results("cobalt quota")], [changed[0]["text"]])
            self.assertEqual(corpus.get_passage("quota/1", current)["text"], changed[0]["text"])

    def test_lexical_ranking_never_calls_the_dense_encoder(self):
        with patch("backend.search.encode_query", side_effect=AssertionError("unexpected embedding")):
            result = search("Rate limits on the API", "lexical")
        scores = [row["bm25_raw"] for row in result["results"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(scores)
        self.assertTrue(all(row["dense_rank"] is None for row in result["results"]))
        for row in result["results"]:
            self.assertEqual(corpus.get_passage(row["chunk_id"], result["corpus_version"])["text"], row["text"])
        self.assertEqual(lexical_results("zzqxzzqx"), [])


if __name__ == "__main__":
    unittest.main()
