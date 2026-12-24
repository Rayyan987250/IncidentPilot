"""Dense pgvector and PostgreSQL FTS branches. Active-index scoped."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.rag.persistence.models import IndexVersionStatus, RagChunk, RagDocument, RagIndexVersion
from app.rag.retrieval.keyword import keyword_or_query
from app.schemas.rag import RetrievalFilters


def _base_query(version_id: uuid.UUID, filters: RetrievalFilters) -> Select[tuple[RagChunk]]:
    stmt = (
        select(RagChunk)
        .join(RagDocument, RagChunk.rag_document_id == RagDocument.id)
        .join(RagIndexVersion, RagDocument.index_version_id == RagIndexVersion.id)
        .where(RagIndexVersion.id == version_id)
        .where(RagIndexVersion.status == IndexVersionStatus.ACTIVE)
        .options(selectinload(RagChunk.document))
    )
    if filters.document_type:
        stmt = stmt.where(RagDocument.document_type == filters.document_type)
    if filters.service:
        stmt = stmt.where(RagDocument.service.contains([filters.service]))
    if filters.environment:
        stmt = stmt.where(RagDocument.environment.contains([filters.environment]))
    return stmt


def dense_search(
    session: Session,
    *,
    version_id: uuid.UUID,
    query_vector: Sequence[float],
    filters: RetrievalFilters,
    limit: int,
) -> list[RagChunk]:
    distance = RagChunk.embedding.cosine_distance(list(query_vector))
    stmt = (
        _base_query(version_id, filters)
        .where(RagChunk.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    )
    return list(session.scalars(stmt).unique().all())


def keyword_search(
    session: Session,
    *,
    version_id: uuid.UUID,
    query: str,
    filters: RetrievalFilters,
    limit: int,
) -> list[RagChunk]:
    or_query = keyword_or_query(query)
    if not or_query:
        return []
    tsq = func.to_tsquery("simple", or_query)
    stmt = (
        _base_query(version_id, filters)
        .where(RagChunk.fts.op("@@")(tsq))
        .order_by(func.ts_rank_cd(RagChunk.fts, tsq).desc(), RagChunk.id)
        .limit(limit)
    )
    return list(session.scalars(stmt).unique().all())
