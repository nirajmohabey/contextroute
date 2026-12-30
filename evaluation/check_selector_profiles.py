"""Replay the published passage lists through all four ONNX CPU graph profiles."""
import argparse
import json
import sys
from pathlib import Path

import onnxruntime as ort

from evaluation.benchmark_demo import DEMO, REPORT, STRATEGIES, differs_by_processor, score_answer


def check(report):
    sys.path.insert(0, str(DEMO))
    from backend.corpus import corpus_rows, corpus_version
    from backend.relevance import MIN_LOGIT, load_relevance_model, select_answer

    if report["corpusVersion"] != corpus_version():
        raise ValueError("Selector replay needs the benchmark's corpus revision.")
    passages = {row["chunk_id"]: row for row in corpus_rows()}
    profiles = {}
    for name in ("ORT_DISABLE_ALL", "ORT_ENABLE_BASIC", "ORT_ENABLE_EXTENDED", "ORT_ENABLE_ALL"):
        model = load_relevance_model(getattr(ort.GraphOptimizationLevel, name))
        checked = 0
        allowed = []
        for group in report["cases"].values():
            for case in group:
                for strategy in STRATEGIES:
                    frozen = case["results"][strategy]
                    ranked = [passages[chunk_id] for chunk_id in frozen["passageIds"]]
                    answer, gate = select_answer(case["query"], ranked, relevance_model=model)
                    observed = score_answer(case, answer, ranked)
                    expected = frozen["answerSelection"]["crossEncoder"]
                    if differs_by_processor(strategy, case["id"], observed, expected):
                        allowed.append(f"{strategy}/{case['id']}")
                        observed = expected
                    if gate["threshold"] != frozen["answerGate"]["threshold"] or observed != expected:
                        raise AssertionError(f"{name}/{strategy}/{case['id']}: expected {expected}, observed {observed}")
                    checked += 1
                    if (strategy, case["id"]) == ("lexical", "ch17"):
                        boundary = {"caseId": case["id"], "strategy": strategy,
                                    "bestLogit": gate["best_logit"], "accepted": gate["accepted"]}
        profiles[name] = {"checked": checked, "processorDependent": allowed, "calibrationCase": boundary}
    return {"onnxruntime": ort.__version__, "provider": "CPUExecutionProvider", "threshold": MIN_LOGIT,
            "corpusVersion": corpus_version(), "method": "Replayed the same 42 questions and top-five passage IDs from each of the three observed rankings. Checked the exact citation, verbatim excerpt and abstention decision for every case against the default-profile benchmark. Two recorded cases may choose their other known answer on a different kind of processor; processorDependent lists each one that did.", "profiles": profiles}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, default=REPORT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    receipt = json.dumps(check(json.loads(args.benchmark.read_text(encoding="utf-8"))), indent=2) + "\n"
    if args.output:
        args.output.write_text(receipt, encoding="utf-8")
    print(receipt, end="")
