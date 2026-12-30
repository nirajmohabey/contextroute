"""Benchmark the production demo locally with its dependencies installed.

Run from the repository root with python -m evaluation.benchmark_demo.
"""
import argparse
import copy
import hashlib
import json
import math
import sys
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
GOLD = ROOT / "evaluation" / "gold_set.json"
CHALLENGE = ROOT / "evaluation" / "passage_challenge.v1.json"
REPORT = DEMO / "public" / "retrieval-benchmark.json"
K = 5
STRATEGIES = ("weighted", "rrf", "lexical")
# The quantized relevance model rounds differently on processors with and without VNNI
# instructions. Across all 126 cases and four graph profiles, only these two choices change.
# Each set holds the citation chosen on each kind of processor. None means no quote was shown.
PROCESSOR_DEPENDENT = {
    ("lexical", "ch17"): {None, "forums_voice_recognition_accuracy.json_4"},
    ("rrf", "gold-09"): {"blogs_ehr_integration_guide.md_3", "forums_epic_integration_issues.json_1"},
}


def normalized(text):
    return " ".join(text.casefold().split())


def text_digest(path):
    # Text-mode newlines produce the same digest on Windows and Linux checkouts.
    return hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def load_cases():
    gold = json.loads(GOLD.read_text(encoding="utf-8"))["items"]
    original = [
        {
            "id": f"gold-{i:02}", "kind": "gold", "query": row["query"],
            "expectedFiles": row["expected_source_files"], "expectedIntent": row["expected_intent"],
            "evidence": [],
        }
        for i, row in enumerate(gold, 1)
    ]
    challenge = json.loads(CHALLENGE.read_text(encoding="utf-8"))["items"]
    sources = {p.name: normalized(p.read_text(encoding="utf-8")) for p in (ROOT / "data").glob("*/*") if p.is_file()}
    seen_ids = set()
    seen_queries = {normalized(case["query"]) for case in original}
    for case in challenge:
        if case["id"] in seen_ids or normalized(case["query"]) in seen_queries:
            raise ValueError(f"Duplicate case: {case['id']}")
        seen_ids.add(case["id"])
        seen_queries.add(normalized(case["query"]))
        if case["kind"] == "unsupported":
            if case["expectedFiles"] or case["evidence"]:
                raise ValueError(f"Unexpected positive labels: {case['id']}")
            continue
        if not case["expectedFiles"] or not case["evidence"]:
            raise ValueError(f"Missing passage labels: {case['id']}")
        for file in case["expectedFiles"]:
            for fragment in case["evidence"]:
                if not fragment.strip() or normalized(fragment) not in sources[file]:
                    raise ValueError(f"Missing evidence in {file}: {fragment}")
    return {"original": original, "challenge": challenge}


def score_case(case, response):
    ranked = response["results"][:K]
    files = [row["file"] for row in ranked]
    source_rank = None
    evidence_rank = None
    evidence_text = None
    for rank, row in enumerate(ranked, 1):
        if row["file"] not in case["expectedFiles"]:
            continue
        if source_rank is None:
            source_rank = rank
        text = normalized(row["text"])
        if case["evidence"] and all(normalized(fragment) in text for fragment in case["evidence"]):
            evidence_rank = rank
            evidence_text = row["text"]
            break
    return {
        "files": files, "sourceRank": source_rank, "evidenceRank": evidence_rank,
        "evidencePassage": evidence_text, "abstained": not ranked, "intent": response["intent"],
    }


def score_answer(case, answer, ranked):
    """Only a displayed, verifiable quote can count as an evidence-bearing answer."""
    matched = False if case["evidence"] else None
    if answer is None:
        return {
            "answered": False, "evidenceMatched": matched, "file": None,
            "rank": None, "text": None, "citationId": None,
        }
    rank = answer["rank"]
    if not 1 <= rank <= len(ranked):
        raise ValueError(f"Invalid citation rank in {case['id']}")
    cited = ranked[rank - 1]
    if (answer["citation_id"] != cited["chunk_id"] or answer["file"] != cited["file"]
            or not answer["text"].strip() or answer["text"] not in cited["text"]):
        raise ValueError(f"Unverifiable quote in {case['id']}")
    if case["evidence"]:
        matched = answer["file"] in case["expectedFiles"] and all(
            normalized(fragment) in normalized(answer["text"]) for fragment in case["evidence"]
        )
    return {
        "answered": True, "evidenceMatched": matched, "file": answer["file"],
        "rank": rank, "text": answer["text"], "citationId": answer["citation_id"],
    }


def differs_by_processor(strategy, case_id, observed, expected):
    """True when two different answers are both recorded for this case, one per kind of processor."""
    known = PROCESSOR_DEPENDENT.get((strategy, case_id), set())
    return observed != expected and {observed["citationId"], expected["citationId"]} <= known


def ranking_metrics(outcomes, rank_key):
    ranks = [row[rank_key] for row in outcomes if row[rank_key] is not None]
    return len(ranks), round(sum(1 / rank for rank in ranks) / len(outcomes), 6)


def summarize(cases, strategy):
    original = cases["original"]
    original_results = [case["results"][strategy] for case in original]
    hits, mrr = ranking_metrics(original_results, "sourceRank")
    positives = [case["results"][strategy] for case in cases["challenge"] if case["kind"] != "unsupported"]
    negatives = [case["results"][strategy] for case in cases["challenge"] if case["kind"] == "unsupported"]
    times = sorted(row["elapsedMs"] for row in [*original_results, *positives, *negatives])
    source_hits, source_mrr = ranking_metrics(positives, "sourceRank")
    evidence_hits, evidence_mrr = ranking_metrics(positives, "evidenceRank")
    abstained = sum(row["abstained"] for row in negatives)
    answer_metrics = {}
    for selector in ("ungated", "crossEncoder"):
        positive_answers = [row["answerSelection"][selector] for row in positives]
        negative_answers = [row["answerSelection"][selector] for row in negatives]
        negatives_answered = sum(row["answered"] for row in negative_answers)
        answer_metrics[selector] = {
            "positivesAnswered": sum(row["answered"] for row in positive_answers),
            "positiveEvidenceAnswers": sum(row["evidenceMatched"] for row in positive_answers),
            "negativesAbstained": len(negatives) - negatives_answered,
            "negativesAnswered": negatives_answered,
        }
    return {
        "latencyMs": {"p95": times[math.ceil(0.95 * len(times)) - 1], "samples": len(times)},
        "original": {
            "count": len(original), "sourceHits": hits, "sourceMRR": mrr,
            "intentMatches": sum(case["results"][strategy]["intent"] == case["expectedIntent"] for case in original),
        },
        "challenge": {
            "positiveCount": len(positives), "negativeCount": len(negatives),
            "sourceHits": source_hits, "sourceMRR": source_mrr,
            "evidenceHits": evidence_hits, "evidenceMRR": evidence_mrr,
            "abstainedNegatives": abstained, "falsePositives": len(negatives) - abstained,
            "answerSelection": answer_metrics,
        },
    }


def build_report():
    sys.path.insert(0, str(DEMO))
    from backend.search import search
    from backend.answers import extract_answer
    from backend.corpus import corpus_rows, corpus_version

    cases = load_cases()
    for strategy in STRATEGIES:
        search("Rate limits on the API", strategy=strategy)
    for group in cases.values():
        for case in group:
            case["results"] = {}
            for strategy in STRATEGIES:
                response = search(case["query"], strategy=strategy)
                outcome = score_case(case, response)
                outcome["elapsedMs"] = response["elapsed_ms"]
                outcome["passageIds"] = [row["chunk_id"] for row in response["results"]]
                ranked = response["results"]
                outcome["answerSelection"] = {
                    "ungated": score_answer(case, extract_answer(ranked), ranked),
                    "crossEncoder": score_answer(case, response["answer"], ranked),
                }
                outcome["answerGate"] = response["answer_gate"]
                case["results"][strategy] = outcome
    positive_count = sum(case["kind"] != "unsupported" for case in cases["challenge"])
    assets = DEMO / "backend" / "assets"
    asset_names = ("encoder.onnx", "vectors.npy", "index.json", "tokenizer.json", "relevance.onnx", "relevance-tokenizer.json")
    return {
        "schemaVersion": 2, "k": K, "corpusVersion": corpus_version(),
        "passageCount": len(corpus_rows()),
        "datasets": {
            "original": {"count": len(cases["original"]), "sha256": text_digest(GOLD)},
            "challenge": {
                "version": 1, "count": len(cases["challenge"]), "positiveCount": positive_count,
                "negativeCount": len(cases["challenge"]) - positive_count, "sha256": text_digest(CHALLENGE),
            },
        },
        "runtime": {package: version(package) for package in ("numpy", "onnxruntime", "tokenizers")},
        "assetSha256": {
            name: (text_digest(assets / name) if name.endswith(".json")
                   else hashlib.sha256((assets / name).read_bytes()).hexdigest())
            for name in asset_names
        },
        "method": {
            "answerThreshold": "A quote requires a cross-encoder logit of at least 0.10. This margin was calibrated on the synthetic challenge to handle near-zero variation between CPU graph optimizations; scores on these cases include that calibration.",
            "source": "A hit requires a labeled filename in the first five results.",
            "evidence": "All labeled text fragments must occur together in one returned passage from a labeled file. Matching ignores case and whitespace runs.",
            "mrr": "A case scores the reciprocal of its first matching rank within five results, or zero for a miss. MRR is the mean across positive cases.",
            "abstention": "An unsupported question passes only when the engine returns zero results.",
            "answers": "The ungated extractor and deployed cross-encoder selector use the same ranked passages. An evidence-bearing answer must quote a displayed passage from a labeled source and contain every evidence fragment within the quote. Unsupported answer abstention counts no displayed answer, even if passages remain visible.",
            "scope": "One small synthetic corpus. Challenge questions and labels were written against its sources before testing the strategies. Original queries have source and intent labels only.",
            "latency": "Warm single-process engine times in milliseconds, including the answer selector. One unmeasured search per strategy loads the models. Nearest-rank p95 over the 42 timed queries per strategy, without HTTP, model download or cold start.",
            "lexical": "Okapi BM25 alone ranks the same indexed chunks, with no query embedding or source boost. All strategies use the same cross-encoder to decide which answer to display.",
        },
        "strategies": {strategy: summarize(cases, strategy) for strategy in STRATEGIES},
        "weightedVsLexical": {
            key: [
                {"id": case["id"], "query": case["query"], "weightedRank": case["results"]["weighted"]["evidenceRank"],
                 "lexicalRank": case["results"]["lexical"]["evidenceRank"]}
                for case in cases["challenge"] if case["kind"] != "unsupported" and
                (case["results"][better]["evidenceRank"] or K + 1) < (case["results"][other]["evidenceRank"] or K + 1)
            ] for key, better, other in (("weightedEarlier", "weighted", "lexical"), ("lexicalEarlier", "lexical", "weighted"))
        },
        "cases": cases,
    }


def differences(report, baseline):
    """List every change from the frozen report, and the processor-dependent answers it allowed."""
    mismatches = []
    allowed = []
    for key in ("datasets", "k", "corpusVersion", "passageCount", "assetSha256"):
        if report[key] != baseline[key]:
            mismatches.append(f"{key}: expected {baseline[key]}, observed {report[key]}")
    cases = copy.deepcopy(report["cases"])
    for group, rows in cases.items():
        frozen = {case["id"]: case["results"] for case in baseline["cases"][group]}
        for case in rows:
            for strategy in STRATEGIES:
                if case["id"] not in frozen:
                    continue
                observed = case["results"][strategy]["answerSelection"]
                expected = frozen[case["id"]][strategy]["answerSelection"]
                if differs_by_processor(strategy, case["id"], observed["crossEncoder"], expected["crossEncoder"]):
                    observed["crossEncoder"] = expected["crossEncoder"]
                    allowed.append(f"{strategy}/{case['id']}")
    for strategy in STRATEGIES:
        summary = summarize(cases, strategy)
        for group in ("original", "challenge"):
            expected = baseline["strategies"][strategy][group]
            observed = summary[group]
            for metric in sorted(expected.keys() | observed.keys()):
                if expected.get(metric) != observed.get(metric):
                    mismatches.append(f"{strategy}/{group}/{metric}: expected {expected.get(metric)}, observed {observed.get(metric)}")
    return mismatches, allowed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPORT)
    parser.add_argument("--check-against", type=Path, help="Verify frozen quality results, excluding machine timings.")
    args = parser.parse_args()
    baseline = json.loads(args.check_against.read_text(encoding="utf-8")) if args.check_against else None
    report = build_report()
    if baseline is not None and args.output.resolve() == args.check_against.resolve():
        raise SystemExit("Write the observed report to a different path than its frozen baseline.")
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if baseline is not None:
        mismatches, allowed = differences(report, baseline)
        if allowed:
            print("Allowed processor-dependent answers: " + ", ".join(allowed), file=sys.stderr)
        if mismatches:
            raise SystemExit("Frozen benchmark differences:\n" + "\n".join(mismatches))
    print(json.dumps(report["strategies"], indent=2))


if __name__ == "__main__":
    main()
