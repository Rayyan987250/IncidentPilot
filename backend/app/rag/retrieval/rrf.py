"""Reciprocal Rank Fusion. Do not mix dense distance with FTS rank scores."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

RRF_K = 60


@dataclass(frozen=True)
class FusionHit:
    chunk_id: UUID
    score: float
    dense_rank: int | None
    keyword_rank: int | None


def _ranks(ordered_ids: list[UUID]) -> dict[UUID, int]:
    seen: dict[UUID, int] = {}
    for index, chunk_id in enumerate(ordered_ids, start=1):
        if chunk_id not in seen:
            seen[chunk_id] = index
    return seen


def fuse_ranks(
    dense_ids: list[UUID],
    keyword_ids: list[UUID],
    *,
    k: int = RRF_K,
    top_n: int = 10,
) -> list[FusionHit]:
    if k < 1:
        raise ValueError("RRF k must be >= 1")
    dense = _ranks(dense_ids)
    keyword = _ranks(keyword_ids)
    scores: dict[UUID, float] = {}
    for chunk_id, rank in dense.items():
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    for chunk_id, rank in keyword.items():
        scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    ordered = sorted(scores.items(), key=lambda item: (-item[1], str(item[0])))
    hits: list[FusionHit] = []
    for chunk_id, score in ordered[:top_n]:
        hits.append(
            FusionHit(
                chunk_id=chunk_id,
                score=score,
                dense_rank=dense.get(chunk_id),
                keyword_rank=keyword.get(chunk_id),
            )
        )
    return hits
