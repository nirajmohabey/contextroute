"""Record and read back two synthetic support turns in a local MLflow store."""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"


def record(store: Path, benchmark: Path) -> dict:
    os.environ["MLFLOW_ENABLE_ASYNC_TRACE_LOGGING"] = "false"
    os.environ["MLFLOW_ENABLE_TELEMETRY"] = "false"
    import mlflow
    from mlflow.tracing.constant import TraceMetadataKey

    sys.path.insert(0, str(DEMO))
    from backend.corpus import corpus_version, get_passage
    from backend.search import search

    report = json.loads(benchmark.read_text(encoding="utf-8"))
    revision = corpus_version()
    if report["corpusVersion"] != revision:
        raise ValueError("The benchmark and the search corpus have different revisions.")
    store.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri("sqlite:///" + (store / "tracking.db").resolve().as_posix())
    experiment_name = "ContextRoute search and retrieval"
    existing = mlflow.get_experiment_by_name(experiment_name)
    experiment_id = existing.experiment_id if existing else mlflow.create_experiment(
        experiment_name, artifact_location=(store / "artifacts").resolve().as_uri())
    mlflow.set_experiment(experiment_id=experiment_id)

    trace_ids = []
    turns = []
    with mlflow.start_run(run_name="Frozen questions and citation follow-up") as run:
        session = "support-" + run.info.run_id
        mlflow.log_params({"corpus_version": revision, "top_k": report["k"],
                           "original_cases": report["datasets"]["original"]["count"],
                           "challenge_cases": report["datasets"]["challenge"]["count"]})
        for strategy, result in report["strategies"].items():
            mlflow.log_metrics({
                strategy + ".passage_hits": result["challenge"]["evidenceHits"],
                strategy + ".supported_answers": result["challenge"]["answerSelection"]["crossEncoder"]["positiveEvidenceAnswers"],
                strategy + ".correct_abstentions": result["challenge"]["answerSelection"]["crossEncoder"]["negativesAbstained"],
                strategy + ".warm_p95_ms": result["latencyMs"]["p95"],
            })
        question = "What are the rate limits on the API?"
        tags = {TraceMetadataKey.TRACE_SESSION: session, "context_route.corpus_version": revision}
        with mlflow.start_span(name="Support question") as turn:
            trace_ids.append(turn.trace_id)
            mlflow.update_current_trace(metadata=tags)
            turn.set_inputs({"question": question})
            with mlflow.start_span(name="search_support", span_type="RETRIEVER") as tool:
                tool.set_inputs({"query": question, "strategy": "weighted"})
                results = search(question)
                tool.set_outputs([row["chunk_id"] for row in results["results"]])
            answer = results["answer"]
            if answer is None:
                raise RuntimeError("The demonstration question has no cited answer.")
            turn.set_outputs({"text": answer["text"], "citationId": answer["citation_id"]})
            turns.append({"question": question, "tool": "search_support", "citationId": answer["citation_id"]})

        with mlflow.start_span(name="Follow-up citation lookup") as turn:
            trace_ids.append(turn.trace_id)
            mlflow.update_current_trace(metadata=tags)
            followup = "Show me the cited source for your previous answer."
            turn.set_inputs({"question": followup, "previousTraceId": trace_ids[0]})
            with mlflow.start_span(name="get_passage", span_type="TOOL") as tool:
                tool.set_inputs({"chunk_id": answer["citation_id"], "corpus_version": revision})
                passage = get_passage(answer["citation_id"], revision)
                if passage is None or answer["text"] not in passage["text"]:
                    raise RuntimeError("The follow-up did not resolve the original quote.")
                tool.set_outputs(passage)
            turn.set_outputs({"file": passage["file"], "chunkId": passage["chunk_id"]})
            turns.append({"question": followup, "tool": "get_passage", "citationId": passage["chunk_id"]})
        for trace_id, turn in zip(trace_ids, turns):
            persisted = mlflow.get_trace(trace_id)
            if (persisted is None or persisted.info.trace_metadata.get(TraceMetadataKey.TRACE_SESSION) != session
                    or turn["tool"] not in {span.name for span in persisted.data.spans}):
                raise RuntimeError("The trace store did not return the recorded conversation.")
            turn["traceId"] = trace_id
            turn["spans"] = [span.name for span in persisted.data.spans]
        return {"tracking": "local SQLite", "mlflowVersion": mlflow.__version__, "runId": run.info.run_id,
                "sessionId": session, "corpusVersion": revision, "turns": turns, "readBack": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store-dir", type=Path, default=ROOT / "evaluation/results/mlflow")
    parser.add_argument("--benchmark", type=Path, default=DEMO / "public/retrieval-benchmark.json")
    parser.add_argument("--output", type=Path)
    options = parser.parse_args()
    receipt = json.dumps(record(options.store_dir, options.benchmark), indent=2) + "\n"
    if options.output:
        options.output.write_text(receipt, encoding="utf-8")
    print(receipt, end="")
