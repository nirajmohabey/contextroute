#!/usr/bin/env python3
"""
ContextRoute — CLI entry for the retrieval engine (retrieve, optional rerank, generate).
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import RETRIEVAL_CONFIG
from src.pipeline import ContextRouteRAG
from src.retrieval.fusion import STRATEGIES


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ContextRoute retrieval examples.")
    parser.add_argument("--strategy", choices=(*STRATEGIES, "lexical"), default="weighted")
    args = parser.parse_args()
    print("ContextRoute")
    print("=" * 60)
    if not (ROOT / "data").exists():
        print("Error: data/ not found. Run: python setup_data.py")
        sys.exit(1)

    rag = ContextRouteRAG()
    if not rag.initialize():
        print("Initialization failed.")
        sys.exit(1)

    print(f"Indexed source files: {rag.document_counts}")
    print(f"Vector chunks: {rag.retrieval_system.vector_store.get_document_count()}")
    print(
        f"Cross-encoder reranking (default): {RETRIEVAL_CONFIG.get('use_reranking_default', False)} "
        "(set use_reranking_default=True in config.py to exercise rerank in this CLI)"
    )
    print()

    queries = [
        "How do I integrate ContextRoute with Epic EHR?",
        "What is the accuracy of voice recognition?",
        "What are the HIPAA compliance features?",
        "How do I troubleshoot voice recognition issues?",
        "What's new in the 2024 AI improvements?",
    ]

    print("Running ContextRoute queries...")
    print("=" * 60)
    failed = False
    for i, q in enumerate(queries, 1):
        print(f"\n[{i}] {q}")
        print("-" * 50)
        t0 = time.time()
        out = rag.query(q, strategy=args.strategy)
        elapsed = time.time() - t0
        intent = out.get("query_intent", "?")
        print(f"Intent: {intent} | fusion: {args.strategy} | pipeline_time: {elapsed:.2f}s")
        if out.get("error"):
            failed = True
            print(f"Query failed ({out['error']})", file=sys.stderr)
        ans = out.get("response", "")
        preview = (ans[:320] + "...") if len(ans) > 320 else ans
        print(preview)
        print(f"Sources: {out.get('sources_used', [])}")

    print("\n" + "=" * 60)
    if failed:
        sys.exit(1)
    print("Done. Per-query trace: logs/pipeline_trace.jsonl")
    print("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(130)
