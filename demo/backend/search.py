"""Hybrid passage retrieval for the small public corpus. No runtime network calls."""
import json
from functools import lru_cache
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .bm25 import BM25Index
from .fusion import fuse, validate_strategy
from .intent import classify_query_intent
from .relevance import select_answer

ASSETS = Path(__file__).with_name("assets")
LIMIT = 5
MAX_QUERY_LENGTH = 500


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
def load_corpus() -> dict:
    return json.loads((ASSETS / "index.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_index():
    index = load_corpus()
    vectors = np.load(ASSETS / "vectors.npy", allow_pickle=False)
    if vectors.shape != (len(index["chunks"]), 384) or not len(vectors):
        raise RuntimeError("Corpus and vector index do not agree.")
    bm25 = BM25Index([chunk["text"] for chunk in index["chunks"]])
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


def passage(chunks: list[dict], pos: int) -> str:
    text = chunks[pos]["text"]
    # The source chunker indexes headings independently. Quote the following body for context.
    if text.startswith("[Section:") and "\n" in text:
        heading = text.split("\n", 1)[1]
        if heading.startswith("#") and "\n" not in heading:
            for following in chunks[pos + 1:]:
                if following["file"] != chunks[pos]["file"]:
                    break
                body = following["text"]
                if not body.startswith("[Section:"):
                    return heading + "\n\n" + body
                next_heading = body.partition("\n")[2]
                if next_heading.startswith("#") and len(next_heading.split()[0]) <= len(heading.split()[0]):
                    break
    return text


def get_passage(chunk_id: str) -> dict | None:
    chunks = load_corpus()["chunks"]
    for pos, chunk in enumerate(chunks):
        if chunk["chunk_id"] == chunk_id:
            return {**chunk, "text": passage(chunks, pos)}
    return None


def search(query: str, strategy: str = "weighted") -> dict:
    validate_strategy(strategy)
    started = perf_counter()
    index, vectors, bm25, tokenizer, model = load_index()
    intent = classify_query_intent(query)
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
    cosine = (vectors @ embedding).astype(np.float64)
    lexical = np.asarray(bm25.scores(query), dtype=np.float64)
    chunks = index["chunks"]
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
                **chunk, **candidate, "text": passage(chunks, pos),
                "score": candidate["fusion_score"] + boost, "boost": boost, "cosine": float(cosine[pos]),
            })
        results.sort(key=lambda item: item["score"], reverse=True)
    results = results[:LIMIT]
    answer, gate = select_answer(query, results)
    return {
        "intent": intent, "mode": "hybrid", "strategy": strategy, "results": results,
        "answer": answer, "answer_gate": gate,
        "elapsed_ms": round((perf_counter() - started) * 1000, 1),
    }
