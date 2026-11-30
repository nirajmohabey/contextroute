import unittest

from evaluation.benchmark_demo import ranking_metrics, score_answer, score_case


class BenchmarkScoringTest(unittest.TestCase):
    def test_evidence_requires_all_fragments_in_one_labeled_passage(self):
        case = {"expectedFiles": ["guide.md"], "evidence": ["first fact", "second fact"]}
        response = {
            "intent": "GENERAL",
            "results": [
                {"file": "other.md", "text": "First fact and second fact"},
                {"file": "guide.md", "text": "First fact"},
                {"file": "guide.md", "text": "Second fact"},
                {"file": "guide.md", "text": "FIRST    FACT and\nsecond fact."},
            ],
        }
        result = score_case(case, response)
        self.assertEqual(result["sourceRank"], 2)
        self.assertEqual(result["evidenceRank"], 4)
        self.assertEqual(result["evidencePassage"], response["results"][3]["text"])

    def test_top_five_cutoff_and_misses_in_mrr_denominator(self):
        case = {"expectedFiles": ["guide.md"], "evidence": ["answer"]}
        rows = [{"file": "other.md", "text": "answer"}] * 5
        rows.append({"file": "guide.md", "text": "answer"})
        miss = score_case(case, {"intent": "GENERAL", "results": rows})
        self.assertIsNone(miss["sourceRank"])
        self.assertIsNone(miss["evidenceRank"])
        self.assertFalse(miss["abstained"])
        empty = score_case(case, {"intent": "GENERAL", "results": []})
        self.assertTrue(empty["abstained"])
        self.assertEqual(ranking_metrics([miss, {"sourceRank": 2}], "sourceRank"), (1, 0.25))

    def test_answer_is_scored_on_the_quote_and_validated_against_its_citation(self):
        case = {"id": "c", "expectedFiles": ["guide.md"], "evidence": ["the key fact"]}
        rows = [{"file": "guide.md", "chunk_id": "guide/0", "text": "More prose. The key fact."}]
        answer = {"rank": 1, "file": "guide.md", "citation_id": "guide/0", "text": "More prose."}
        self.assertFalse(score_answer(case, answer, rows)["evidenceMatched"])
        self.assertTrue(score_answer(case, {**answer, "text": "The key fact."}, rows)["evidenceMatched"])
        with self.assertRaises(ValueError):
            score_answer(case, {**answer, "text": "Invented quote"}, rows)
        unanswered = score_answer({"id": "unsupported", "evidence": []}, None, rows)
        self.assertFalse(unanswered["answered"])
        self.assertIsNone(unanswered["evidenceMatched"])


if __name__ == "__main__":
    unittest.main()
