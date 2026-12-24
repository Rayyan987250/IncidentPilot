"""Deterministic ranking metrics. No quality thresholds."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def precision_at_k(retrieved: Sequence[str], relevant: set[str], k: int) -> float:
    top = list(retrieved[:k])
    if not top:
        return 0.0
    hits = sum(1 for item in top if item in relevant)
    return hits / len(top)


def recall_at_k(retrieved: Sequence[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(retrieved[:k]) & relevant) / len(relevant)


def mean_reciprocal_rank(retrieved: Sequence[str], relevant: set[str]) -> float:
    for index, item in enumerate(retrieved, start=1):
        if item in relevant:
            return 1.0 / index
    return 0.0


def _dcg(gains: Sequence[float]) -> float:
    total = 0.0
    for index, gain in enumerate(gains, start=1):
        total += gain / math.log2(index + 1)
    return total


def ndcg_at_k(
    retrieved: Sequence[str],
    grades: Mapping[str, float],
    k: int,
) -> float:
    gains = [float(grades.get(item, 0.0)) for item in retrieved[:k]]
    ideal = sorted((float(v) for v in grades.values()), reverse=True)[:k]
    denom = _dcg(ideal)
    if denom == 0:
        return 0.0
    return _dcg(gains) / denom


def context_precision(cited: Sequence[str], relevant: set[str]) -> float:
    return precision_at_k(cited, relevant, k=len(cited) if cited else 0)


def context_recall(cited: Sequence[str], relevant: set[str]) -> float:
    return recall_at_k(cited, relevant, k=max(len(cited), len(relevant)))


def mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)
