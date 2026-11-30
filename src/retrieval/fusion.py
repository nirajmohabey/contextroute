"""Shared dense and lexical fusion for the reference engine and the portable demo."""
import numpy as np


RRF_K = 60
STRATEGIES = ("weighted", "rrf")


def validate_strategy(strategy: str) -> str:
    if strategy not in STRATEGIES:
        raise ValueError("Choose the weighted or rrf ranking strategy.")
    return strategy


def _normalized(values: np.ndarray) -> np.ndarray:
    return (values - values.min()) / (values.max() - values.min() + 1e-12)


def _ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(-values, kind="stable")
    ranks = np.empty(len(order), dtype=np.int64)
    ranks[order] = np.arange(1, len(order) + 1)
    return ranks


def fuse(dense: np.ndarray, bm25: np.ndarray, pool_size: int, dense_weight: float,
         bm25_weight: float, strategy: str = "weighted") -> list[dict]:
    """Rank the pre-boost pool. Input order breaks ties consistently in both engines."""
    validate_strategy(strategy)
    if len(dense) != len(bm25):
        raise ValueError("Dense and lexical scores must describe the same corpus.")
    if not len(dense) or pool_size <= 0:
        return []
    dense_norm, bm25_norm = _normalized(dense), _normalized(bm25)
    dense_ranks, lexical_ranks = _ranks(dense), _ranks(bm25)
    lexical_hit = bm25 > 0
    raw = None
    if strategy == "rrf":
        raw = 1.0 / (RRF_K + dense_ranks) + np.where(lexical_hit, 1.0 / (RRF_K + lexical_ranks), 0.0)
        # The two rank-1 lists can contribute at most 2/(k+1). Preserve the boost scale.
        fused = raw * ((RRF_K + 1) / 2)
    else:
        fused = dense_weight * dense_norm + bm25_weight * bm25_norm
    rows = []
    for pos in np.argsort(-fused, kind="stable")[:pool_size]:
        rows.append({
            "index": int(pos), "dense": float(dense_norm[pos]), "bm25": float(bm25_norm[pos]),
            "dense_rank": int(dense_ranks[pos]), "lexical_rank": int(lexical_ranks[pos]) if lexical_hit[pos] else None,
            "fusion_score": float(fused[pos]), "rrf_raw": float(raw[pos]) if raw is not None else None,
        })
    return rows
