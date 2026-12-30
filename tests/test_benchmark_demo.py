import copy
import json
import unittest

from evaluation.benchmark_demo import REPORT, differences, ranking_metrics, score_answer, score_case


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


class FrozenComparisonTest(unittest.TestCase):
    def setUp(self):
        self.baseline = json.loads(REPORT.read_text(encoding="utf-8"))

    def compare(self, case_id, strategy, citation):
        """Compare after one case's displayed answer changes to a passage it retrieved, or to none."""
        report = copy.deepcopy(self.baseline)
        case = next(row for rows in report["cases"].values() for row in rows if row["id"] == case_id)
        answers = case["results"][strategy]["answerSelection"]
        if citation is None:
            answers["crossEncoder"] = score_answer(case, None, [])
        else:
            self.assertIn(citation, case["results"][strategy]["passageIds"])
            answers["crossEncoder"] = {**answers["ungated"], "citationId": citation}
        return differences(report, self.baseline)

    def test_the_frozen_report_matches_itself(self):
        self.assertEqual(differences(self.baseline, self.baseline), ([], []))

    def test_the_recorded_answer_from_the_other_processor_is_allowed_and_named(self):
        mismatches, allowed = self.compare("ch17", "lexical", "forums_voice_recognition_accuracy.json_4")
        self.assertEqual((mismatches, allowed), ([], ["lexical/ch17"]))

    def test_any_other_answer_to_that_question_still_fails(self):
        mismatches, allowed = self.compare("ch17", "lexical", "blogs_security_best_practices.md_37")
        self.assertEqual(allowed, [])
        self.assertIn("lexical/challenge/answerSelection", mismatches[0])

    def test_the_same_question_in_another_ranking_still_fails(self):
        self.assertTrue(self.compare("ch17", "weighted", None)[0])

    def test_another_question_losing_its_answer_still_fails(self):
        mismatches, allowed = self.compare("ch01", "lexical", None)
        self.assertEqual(allowed, [])
        self.assertTrue(mismatches)


if __name__ == "__main__":
    unittest.main()
