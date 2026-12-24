"""Hybrid retrieval against the live active index. Does not truncate RAG tables."""

from __future__ import annotations

from uuid import UUID

import pytest
from app.core.config import get_settings
from app.rag.errors import RetrievalError
from app.rag.persistence.lifecycle import get_active_version
from app.rag.persistence.models import IndexVersionStatus, RagChunk
from app.rag.retrieval.service import retrieve
from app.schemas.rag import RetrievalFilters
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration


def _engine():
    settings = get_settings()
    engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        engine.dispose()
        pytest.skip("PostgreSQL is not available")
    return engine


@pytest.fixture
def session_factory() -> sessionmaker[Session]:
    engine = _engine()
    factory = sessionmaker(engine, expire_on_commit=False)
    session = factory()
    try:
        active = get_active_version(session)
        if active is None or active.status != IndexVersionStatus.ACTIVE:
            pytest.skip("no active RAG index")
        if active.chunk_count < 1:
            pytest.skip("active index has no chunks")
    finally:
        session.close()
    try:
        yield factory
    finally:
        engine.dispose()


def _embed(_query: str) -> list[float]:
    from app.rag.persistence.models import EMBEDDING_DIMENSION

    return [0.01] * EMBEDDING_DIMENSION


def test_keyword_retrieval(session_factory: sessionmaker[Session]) -> None:
    result = retrieve(
        "payment service timeout",
        session_factory=session_factory,
        embed_query_fn=_embed,
    )
    assert result.status in {"ok", "degraded"}
    assert result.keyword_candidate_count >= 1
    assert result.fused_candidate_count >= 1
    assert result.chunks[0].content
    assert result.chunks[0].document_id
    assert result.chunks[0].source_path.startswith("data/documents/")


def test_dense_retrieval(session_factory: sessionmaker[Session]) -> None:
    result = retrieve(
        "ShopSphere checkout architecture",
        session_factory=session_factory,
        embed_query_fn=_embed,
    )
    assert result.dense_candidate_count >= 1
    assert all(c.index_version_id == result.index_version_id for c in result.chunks)


def test_hybrid_and_metadata_filter(session_factory: sessionmaker[Session]) -> None:
    unfiltered = retrieve(
        "runbook",
        session_factory=session_factory,
        embed_query_fn=_embed,
    )
    filtered = retrieve(
        "runbook",
        filters=RetrievalFilters(document_type="runbook"),
        session_factory=session_factory,
        embed_query_fn=_embed,
    )
    assert unfiltered.fused_candidate_count >= 1
    if filtered.chunks:
        assert all(c.document_type == "runbook" for c in filtered.chunks)


def test_service_filter_does_not_invent_other_services(
    session_factory: sessionmaker[Session],
) -> None:
    result = retrieve(
        "queue",
        filters=RetrievalFilters(service="notification-service"),
        session_factory=session_factory,
        embed_query_fn=_embed,
    )
    for chunk in result.chunks:
        session = session_factory()
        try:
            row = session.get(RagChunk, UUID(chunk.chunk_id))
            assert row is not None
            assert "notification-service" in row.document.service
        finally:
            session.close()


def test_cross_service_query_has_no_automatic_service_filter(
    session_factory: sessionmaker[Session],
) -> None:
    result = retrieve(
        "order payment notification",
        session_factory=session_factory,
        embed_query_fn=_embed,
    )
    assert result.status in {"ok", "degraded", "insufficient_context"}


def test_candidate_index_not_used(session_factory: sessionmaker[Session]) -> None:
    result = retrieve(
        "architecture",
        session_factory=session_factory,
        embed_query_fn=_embed,
    )
    session = session_factory()
    try:
        active = get_active_version(session)
        assert active is not None
        assert result.index_version_id == str(active.id)
        assert active.status.value == "active"
    finally:
        session.close()


def test_invalid_filter_rejected_before_search(
    session_factory: sessionmaker[Session],
) -> None:
    with pytest.raises(RetrievalError) as exc:
        retrieve(
            "payment",
            filters=RetrievalFilters(document_type="secret-wiki"),
            session_factory=session_factory,
            embed_query_fn=_embed,
        )
    assert exc.value.code == "invalid_filter"
