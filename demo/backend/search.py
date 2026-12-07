"""Hybrid passage retrieval for the small public corpus. No runtime network calls."""
from functools import lru_cache
from time import perf_counter

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .bm25 import BM25Index
from .corpus import ASSETS, corpus_rows, corpus_version, get_passage, load_corpus
from .fusion import STRATEGIES as FUSION_STRATEGIES, fuse
from .intent import classify_query_intent
from .relevance import select_answer

LIMIT = 5
MAX_QUERY_LENGTH = 500
STRATEGIES = (*FUSION_STRATEGIES, "lexical")


def validate_strategy(strategy: str) -> str:
    if strategy not in STRATEGIES:
        raise ValueError("Choose weighted, rrf or lexical ranking.")
    return strategy


def validate_query(payload: object) -> str:
    query = payload.get("query") if isinstance(payload, dict) else None
    if not isinstance(query, str):
        raise ValueError("Enter a question as text.")
    query = query.strip()
    if not query or len(query) > MAX_QUERY_LENGTH or not any(ch.isalnum() for ch in query):
        raise ValueError("Enter a question of 1 to 500 characters containing a letter or number.")
    try:
        query.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("Enter valid Unicode text.") from exc
    return query


@lru_cache(maxsize=1)
def lexical_index():
    return BM25Index([chunk["text"] for chunk in load_corpus()["chunks"]])


@lru_cache(maxsize=1)
def load_index():
    index = load_corpus()
    vectors = np.load(ASSETS / "vectors.npy", allow_pickle=False)
    if vectors.shape != (len(index["chunks"]), 384) or not len(vectors):
        raise RuntimeError("Corpus and vector index do not agree.")
    bm25 = lexical_index()
    tokenizer = Tokenizer.from_file(str(ASSETS / "tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.enable_truncation(max_length=256)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    model = ort.InferenceSession(
        str(ASSETS / "encoder.onnx"), sess_options=options, providers=["CPUExecutionProvider"],
    )
    return index, vectors, bm25, tokenizer, model


def encode_query(query: str) -> np.ndarray:
    _, _, _, tokenizer, model = load_index()
    tokens = tokenizer.encode(query)
    inputs = {
        "input_ids": np.asarray([tokens.ids], dtype=np.int64),
        "token_type_ids": np.asarray([tokens.type_ids], dtype=np.int64),
        "attention_mask": np.asarray([tokens.attention_mask], dtype=np.int64),
    }
    # There is no padding for a single question. Mean pooling matches the reference encoder.
    hidden = model.run(["last_hidden_state"], inputs)[0][0]
    embedding = hidden.mean(axis=0)
    embedding /= np.linalg.norm(embedding) + 1e-12
    return embedding


def hybrid_results(query: str, strategy: str, intent: str) -> list[dict]:
    index, vectors, bm25, _, _ = load_index()
    cosine = (vectors @ encode_query(query)).astype(np.float64)
    lexical = np.asarray(bm25.scores(query), dtype=np.float64)
    chunks = corpus_rows()
    results = []
    # Normalization always produces a top result. Suppress weak, unsupported matches.
    max_cosine = cosine.max()
    if max_cosine >= 0.30 or (max_cosine >= 0.20 and lexical.max() >= 5.0):
        candidates = fuse(
            cosine, lexical, LIMIT * index["pool_multiplier"], index["dense_weight"], index["bm25_weight"], strategy,
        )
        for candidate in candidates:
            pos = candidate.pop("index")
            chunk = chunks[pos]
            boost = index["boosts"][intent][chunk["type"]]
            results.append({
                **chunk, **candidate,
                "score": candidate["fusion_score"] + boost, "boost": boost, "cosine": float(cosine[pos]),
            })
        results.sort(key=lambda item: item["score"], reverse=True)
    return results[:LIMIT]


def lexical_results(query: str) -> list[dict]:
    chunks = corpus_rows()
    return [{
        **chunks[pos], "score": score, "bm25_raw": score,
        "lexical_rank": rank, "dense_rank": None, "cosine": None, "rrf_raw": None,
        "dense": None, "bm25": score, "fusion_score": None, "boost": 0,
    } for rank, (pos, score) in enumerate(lexical_index().ranked(query, LIMIT), 1)]


def search(query: str, strategy: str = "weighted") -> dict:
    validate_strategy(strategy)
    started = perf_counter()
    intent = classify_query_intent(query)
    results = lexical_results(query) if strategy == "lexical" else hybrid_results(query, strategy, intent)
    answer, gate = select_answer(query, results)
    return {
        "intent": intent, "mode": "lexical" if strategy == "lexical" else "hybrid",
        "strategy": strategy, "results": results, "corpus_version": corpus_version(),
        "answer": answer, "answer_gate": gate,
        "elapsed_ms": round((perf_counter() - started) * 1000, 1),
    }
