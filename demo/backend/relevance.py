"""Select evidence for the answer without altering retrieval order."""
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .answers import extract_answer

ASSETS = Path(__file__).with_name("assets")
# Quantized CPU kernels can disagree on the sign of a near-zero relevance logit.
# Keep a conservative margin around the model's midpoint before showing a quote.
MIN_LOGIT = 0.10


@lru_cache(maxsize=1)
def load_relevance_model(optimization_level=None):
    tokenizer = Tokenizer.from_file(str(ASSETS / "relevance-tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    options = ort.SessionOptions()
    if optimization_level is not None:
        options.graph_optimization_level = optimization_level
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    model = ort.InferenceSession(
        str(ASSETS / "relevance.onnx"), sess_options=options, providers=["CPUExecutionProvider"],
    )
    return tokenizer, model


def select_answer(query: str, results: list[dict], *, relevance_model=None) -> tuple[dict | None, dict]:
    candidates = []
    pairs = []
    for rank, result in enumerate(results, 1):
        answer = extract_answer([result])
        if answer is not None:
            candidates.append({**answer, "rank": rank})
            source_title = Path(result["file"]).stem.replace("_", " ")
            pairs.append((query, source_title + "\n" + result["text"]))

    best_logit = None
    selected = None
    if pairs:
        tokenizer, model = relevance_model if relevance_model is not None else load_relevance_model()
        batch = tokenizer.encode_batch(pairs)
        inputs = {
            "input_ids": np.array([item.ids for item in batch], dtype=np.int64),
            "attention_mask": np.array([item.attention_mask for item in batch], dtype=np.int64),
            "token_type_ids": np.array([item.type_ids for item in batch], dtype=np.int64),
        }
        logits = model.run(["logits"], inputs)[0].ravel()
        best = int(np.argmax(logits))
        best_logit = float(logits[best])
        if best_logit >= MIN_LOGIT:
            selected = candidates[best]
    return selected, {"threshold": MIN_LOGIT, "best_logit": best_logit, "accepted": selected is not None}
