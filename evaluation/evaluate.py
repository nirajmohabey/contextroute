"""
Offline evaluation: Hit@k, MRR, intent accuracy; optional rerank alpha sweep.

  python -m evaluation.evaluate
  python -m evaluation.evaluate --rerank-sweep
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import classify_query_intent  # noqa: E402
from src.pipeline import ContextRouteRAG  # noqa: E402


def _source_name(doc: Dict[str, Any]) -> str:
    sf = doc.get("source_file") or ""
    if sf:
        return sf
    fp = doc.get("filepath") or ""
    return Path(str(fp)).name if fp else ""


def _matches_expected(doc: Dict[str, Any], expected_files: List[str]) -> bool:
    name = _source_name(doc)
    if not name:
        return False
    return any(name == exp or name.endswith(exp) for exp in expected_files)


def hit_at_k(results: List[Dict[str, Any]], expected_files: List[str], k: int) -> bool:
    for doc in results[:k]:
        if _matches_expected(doc, expected_files):
            return True
    return False


def mrr(results: List[Dict[str, Any]], expected_files: List[str]) -> float:
    for rank, doc in enumerate(results, start=1):
        if _matches_expected(doc, expected_files):
            return 1.0 / rank
    return 0.0


def load_gold(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["items"]


def run_metrics(rag: ContextRouteRAG, items: List[Dict[str, Any]], k: int) -> Tuple[dict, List[str]]:
    rs = rag.retrieval_system
    intent_ok = 0
    hits_no = 0
    hits_rr = 0
    mrr_no = 0.0
    mrr_rr = 0.0
    failures: List[str] = []

    for it in items:
        q = it["query"]
        exp_intent = it["expected_intent"]
        exp_files = it["expected_source_files"]

        if classify_query_intent(q) == exp_intent:
            intent_ok += 1

        res_no = rs.search(q, top_k=k, use_reranking=False)
        res_rr = rs.search(q, top_k=k, use_reranking=True)

        if hit_at_k(res_no, exp_files, k):
            hits_no += 1
        if hit_at_k(res_rr, exp_files, k):
            hits_rr += 1
        if not hit_at_k(res_rr, exp_files, k):
            failures.append(
                f"{q!r} -> expected one of {exp_files}; top@5: {[_source_name(d) for d in res_rr[:5]]}"
            )

        mrr_no += mrr(res_no, exp_files)
        mrr_rr += mrr(res_rr, exp_files)

    n = len(items)
    summary = {
        "n_queries": n,
        "k": k,
        "intent_accuracy": intent_ok / n,
        f"hit_at_{k}_no_rerank": hits_no / n,
        f"hit_at_{k}_rerank_default": hits_rr / n,
        "mrr_no_rerank": mrr_no / n,
        "mrr_rerank_default": mrr_rr / n,
    }
    return summary, failures


def run_rerank_sweep(rag: ContextRouteRAG, items: List[Dict[str, Any]], k: int) -> List[dict]:
    """Compare no rerank vs CE rerank at several alphas (normalized CE scores)."""
    rs = rag.retrieval_system
    rows: List[dict] = []

    def aggregate(use_rr: bool, alpha: float | None) -> dict:
        m_sum = 0.0
        h_sum = 0
        for it in items:
            q = it["query"]
            exp = it["expected_source_files"]
            if use_rr:
                res = rs.search(q, top_k=k, use_reranking=True, rerank_alpha=alpha)
            else:
                res = rs.search(q, top_k=k, use_reranking=False)
            m_sum += mrr(res, exp)
            if hit_at_k(res, exp, k):
                h_sum += 1
        n = len(items)
        return {
            "mrr": round(m_sum / n, 4),
            f"hit_at_{k}": round(h_sum / n, 4),
        }

    rows.append({"mode": "no_rerank", "alpha": None, **aggregate(False, None)})
    for a in (0.3, 0.5, 0.7):
        rows.append({"mode": "rerank", "alpha": a, **aggregate(True, a)})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="ContextRoute offline retrieval evaluation")
    parser.add_argument(
        "--rerank-sweep",
        action="store_true",
        help="Print MRR/Hit@k for no-rerank vs rerank alphas 0.3/0.5/0.7",
    )
    args = parser.parse_args()

    gold_path = Path(__file__).resolve().parent / "gold_set.json"
    items = load_gold(gold_path)
    k = 5

    rag = ContextRouteRAG()
    if not rag.initialize():
        print("Failed to initialize ContextRoute engine (missing data?).")
        sys.exit(1)

    out_dir = Path(__file__).resolve().parent / "results"
    out_dir.mkdir(exist_ok=True)

    if args.rerank_sweep:
        print("=== Rerank alpha sweep (normalized CE + retrieval in reranker) ===")
        sweep = run_rerank_sweep(rag, items, k)
        for row in sweep:
            print(f"  {row}")
        (out_dir / "rerank_sweep.json").write_text(
            json.dumps(sweep, indent=2), encoding="utf-8"
        )
        print(f"\nWrote {out_dir / 'rerank_sweep.json'}")
        return

    summary, failures = run_metrics(rag, items, k)
    n = summary["n_queries"]

    print("=== ContextRoute evaluation ===")
    print(
        f"Gold queries: {n}  (Hit@{k} / MRR on expected source files; "
        "tiny corpus - interpret qualitatively.)"
    )
    print()
    print("Intent classification (exact match vs gold_set):")
    print(f"  Accuracy: {int(summary['intent_accuracy'] * n)}/{n} ({100 * summary['intent_accuracy']:.1f}%)")
    print()
    print(f"Retrieval Hit@{k} (any expected file in top {k}):")
    print(
        f"  No rerank: {100 * summary[f'hit_at_{k}_no_rerank']:.1f}%  "
        f"(config default rerank path: {100 * summary[f'hit_at_{k}_rerank_default']:.1f}%)"
    )
    print()
    print("Mean Reciprocal Rank (first expected file):")
    print(f"  No rerank: {summary['mrr_no_rerank']:.3f}")
    print(f"  Rerank (config alpha): {summary['mrr_rerank_default']:.3f}")
    print()
    if failures:
        print("Queries where reranked top-5 missed (if any):")
        for line in failures[:8]:
            print(f"  - {line}")

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nWrote {out_dir / 'summary.json'}")
    print("Run: python -m evaluation.evaluate --rerank-sweep")


if __name__ == "__main__":
    main()
