"""
Lexical BM25 over chunk corpus (no extra dependencies).
Used with dense retrieval for hybrid ranking on rare / exact-match terms.
"""
from __future__ import annotations

import math
import re
from typing import List


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25Index:
    """Okapi BM25; built once per corpus snapshot."""

    def __init__(self, corpus: List[str], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.tokenized = [_tokenize(c) for c in corpus]
        self.N = len(self.tokenized)
        if self.N == 0:
            self.avgdl = 0.0
            self.idf: dict = {}
            return
        self.avgdl = sum(len(d) for d in self.tokenized) / self.N
        df: dict = {}
        for doc in self.tokenized:
            seen = set(doc)
            for w in seen:
                df[w] = df.get(w, 0) + 1
        self.idf = {}
        for w, freq in df.items():
            self.idf[w] = math.log((self.N - freq + 0.5) / (freq + 0.5) + 1.0)

    def _score_one_doc(self, doc_idx: int, q_terms: List[str]) -> float:
        doc = self.tokenized[doc_idx]
        dl = len(doc) or 1
        tf: dict = {}
        for w in doc:
            tf[w] = tf.get(w, 0) + 1
        s = 0.0
        for w in q_terms:
            if w not in tf:
                continue
            idf = self.idf.get(w, 0.0)
            f = tf[w]
            denom = f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1.0))
            s += idf * (f * (self.k1 + 1)) / denom
        return s

    def scores(self, query: str) -> List[float]:
        if self.N == 0:
            return []
        q_terms = _tokenize(query)
        return [self._score_one_doc(i, q_terms) for i in range(self.N)]

    def scores_for_indices(self, query: str, indices: List[int]) -> List[float]:
        """Same Okapi score as scores()[i] for each i in indices (for capped BM25 scoring)."""
        if self.N == 0:
            return []
        q_terms = _tokenize(query)
        return [self._score_one_doc(int(i), q_terms) for i in indices]

    def ranked(self, query: str, limit: int) -> list[tuple[int, float]]:
        hits = ((pos, score) for pos, score in enumerate(self.scores(query)) if score > 0)
        return sorted(hits, key=lambda hit: hit[1], reverse=True)[:limit]
