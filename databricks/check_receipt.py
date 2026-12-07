"""Offline consistency check for the published managed results and the app's current corpus."""
import argparse
import json
import math
import sys
from hashlib import sha256
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "demo"), str(ROOT)]
from backend.corpus import ASSETS, corpus_rows, corpus_version
from evaluation.benchmark_demo import load_cases, normalized


def check():
    receipt = json.loads((ROOT / "demo/public/databricks-retrieval.json").read_text(encoding="utf-8"))
    corpus = {p["chunk_id"]: p for p in corpus_rows()}
    suites = load_cases()
    cases = suites["original"] + suites["challenge"]
    assert receipt["platform"] == "Databricks Free Edition" and receipt["engine"] == "Databricks AI Search"
    assert receipt["corpus_version"] == corpus_version()
    assert receipt["vector_sha256"] == sha256((ASSETS / "vectors.npy").read_bytes()).hexdigest()
    assert receipt["index_type"] == "DELTA_SYNC" and receipt["pipeline_type"] == "TRIGGERED"
    for resource in ("endpoint_id", "pipeline_id", "delta_table_id"):
        assert str(UUID(receipt["native_ids"][resource])) == receipt["native_ids"][resource]
    assert receipt["indexed_rows"] == receipt["passage_count"] == len(corpus)
    assert receipt["query_count"] == len(cases) == 42 and receipt["top_k"] == 5
    assert receipt["resource_cleanup"] == {"index_deleted": True, "endpoint_deleted": True, "source_table_deleted": True}
    for case, record in zip(cases, receipt["queries"], strict=True):
        assert (record["id"], record["query"]) == (case["id"], case["query"])
        assert record["duration_ms"] >= 0
        hits = record["hits"]
        assert len(hits) == len({h["chunk_id"] for h in hits}) == receipt["top_k"]
        match = False
        for hit in hits:
            passage = corpus[hit["chunk_id"]]
            assert (hit["file"], hit["type"]) == (passage["file"], passage["type"])
            assert math.isfinite(hit["score"])
            match |= hit["file"] in case["expectedFiles"] and all(
                normalized(fragment) in normalized(passage["text"]) for fragment in case["evidence"]
            )
        assert record["expected_match_in_top5"] == (match if case["expectedFiles"] else None)
    print(f"Verified {len(cases)} recorded managed queries against {len(corpus)} versioned passages.")


def check_sql():
    """Cross-check the Managed SQL scores and top-five boundary against local exact cosine."""
    import numpy as np
    from backend.search import encode_query
    report = json.loads((ROOT / "demo/public/databricks-sql-retrieval.json").read_text(encoding="utf-8"))
    assert report["platform"] == "Databricks Free Edition"
    assert report["engine"] == "Databricks SQL" and report["query_type"] == "EXACT_COSINE"
    assert str(UUID(report["statement_id"])) == report["statement_id"]
    assert report["corpus_version"] == corpus_version()
    rows = corpus_rows()
    positions = {r["chunk_id"]: i for i, r in enumerate(rows)}
    vectors = np.load(ASSETS / "vectors.npy", allow_pickle=False).astype(np.float64)
    norms = np.linalg.norm(vectors, axis=1)
    cases = load_cases()
    cases = cases["original"] + cases["challenge"]
    assert len(cases) == report["query_count"] == 42 and len(rows) == report["passage_count"]
    for case, record in zip(cases, report["queries"], strict=True):
        assert (case["id"], case["query"]) == (record["id"], record["query"])
        query = encode_query(case["query"]).astype(np.float64)
        scores = (vectors @ query) / (norms * np.linalg.norm(query))
        boundary = np.sort(scores)[-5]
        assert len(record["hits"]) == len({h["chunk_id"] for h in record["hits"]}) == report["top_k"] == 5
        returned_scores = [hit["score"] for hit in record["hits"]]
        assert returned_scores == sorted(returned_scores, reverse=True), f"Unordered SQL ranking for {case['id']}"
        match = False
        for hit in record["hits"]:
            i = positions[hit["chunk_id"]]
            assert (hit["file"], hit["type"]) == (rows[i]["file"], rows[i]["type"])
            assert abs(hit["score"] - scores[i]) < 1e-6 and scores[i] >= boundary - 1e-6
            match |= hit["file"] in case["expectedFiles"] and all(
                normalized(fragment) in normalized(rows[i]["text"]) for fragment in case["evidence"]
            )
        assert record["expected_match_in_top5"] == (match if case["expectedFiles"] else None)
    print(f"Verified all {len(cases) * 5} Databricks SQL hits and cosine scores against the local corpus.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql", action="store_true", help="Validate the optional Databricks SQL receipt")
    args = parser.parse_args()
    if args.sql:
        check_sql()
    else:
        check()
