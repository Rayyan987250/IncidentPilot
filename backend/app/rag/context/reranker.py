"""Reranker protocol. Baseline is NoOp; no Qwen3 or cross-encoder in Phase 6."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.schemas.rag import RetrievedChunk

RELEVANT = "relevant"
PARTIALLY_RELEVANT = "partially_relevant"
IRRELEVANT = "irrelevant"

NOOP_RERANKER_ID = "noop_v1"


@dataclass(frozen=True)
class RerankDecision:
    chunk: RetrievedChunk
    relevance: str
    score: float | None
    rejection_reason: str | None


class Reranker(Protocol):
    id: str

    def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RerankDecision]: ...


class NoOpReranker:
    """Preserves RRF order. Does not score or drop by fusion/vector similarity."""

    id = NOOP_RERANKER_ID

    def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RerankDecision]:
        del query
        decisions: list[RerankDecision] = []
        for chunk in chunks:
            if not chunk.content.strip():
                decisions.append(
                    RerankDecision(
                        chunk=chunk,
                        relevance=IRRELEVANT,
                        score=None,
                        rejection_reason="empty_content",
                    )
                )
            else:
                decisions.append(
                    RerankDecision(
                        chunk=chunk,
                        relevance=RELEVANT,
                        score=None,
                        rejection_reason=None,
                    )
                )
        return decisions
