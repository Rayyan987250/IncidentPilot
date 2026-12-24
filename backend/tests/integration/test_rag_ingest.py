"""Phase 4 ingest against PostgreSQL. Embeddings are mocked unless noted."""

from __future__ import annotations

import pytest
from app.core.config import get_settings
from app.rag.errors import EmbeddingError, IndexLifecycleError
from app.rag.ingestion.pipeline import ingest_approved_index
from app.rag.ingestion.registry import EXPECTED_DOCUMENT_COUNT
from app.rag.persistence.lifecycle import get_active_version
from app.rag.persistence.models import (
    EMBEDDING_DIMENSION,
    IndexVersionStatus,
    IngestionRunStatus,
    RagIndexVersion,
    RagIngestionRun,
)
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

pytestmark = pytest.mark.integration

_TRUNCATE = text(
    "TRUNCATE rag_ingestion_runs, rag_chunks, rag_documents, rag_index_versions CASCADE"
)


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
    session.execute(_TRUNCATE)
    session.commit()
    session.close()
    try:
        yield factory
    finally:
        session = factory()
        session.execute(_TRUNCATE)
        session.commit()
        session.close()
        engine.dispose()


def _embed(texts: list[str]) -> list[list[float]]:
    return [[0.01 + (i * 0.0001)] * EMBEDDING_DIMENSION for i, _ in enumerate(texts)]


def test_ingest_activates_only_after_validation(session_factory: sessionmaker[Session]) -> None:
    result = ingest_approved_index(
        session_factory=session_factory,
        embed_fn=_embed,
        activate=True,
    )
    assert result["status"] == IndexVersionStatus.ACTIVE.value
    assert result["document_count"] == EXPECTED_DOCUMENT_COUNT
    assert result["chunk_count"] > 0
    session = session_factory()
    try:
        active = get_active_version(session)
        assert active is not None
        assert str(active.id) == result["version_id"]
        run = session.scalar(select(RagIngestionRun))
        assert run is not None
        assert run.status == IngestionRunStatus.SUCCEEDED
    finally:
        session.close()


def test_failed_ingest_preserves_previous_active(
    session_factory: sessionmaker[Session],
) -> None:
    first = ingest_approved_index(session_factory=session_factory, embed_fn=_embed)
    first_id = first["version_id"]

    def boom(_texts: list[str]) -> list[list[float]]:
        raise EmbeddingError("simulated ollama down", code="ollama_unavailable")

    with pytest.raises(EmbeddingError):
        ingest_approved_index(session_factory=session_factory, embed_fn=boom)

    session = session_factory()
    try:
        active = get_active_version(session)
        assert active is not None
        assert str(active.id) == first_id
        failed = session.scalars(
            select(RagIndexVersion).where(RagIndexVersion.status == IndexVersionStatus.FAILED)
        ).all()
        assert len(failed) == 1
        failed_runs = session.scalars(
            select(RagIngestionRun).where(RagIngestionRun.status == IngestionRunStatus.FAILED)
        ).all()
        assert len(failed_runs) == 1
        assert failed_runs[0].error_details
    finally:
        session.close()


def test_invalid_vectors_fail_candidate(session_factory: sessionmaker[Session]) -> None:
    ingest_approved_index(session_factory=session_factory, embed_fn=_embed)

    def short(_texts: list[str]) -> list[list[float]]:
        return [[0.1] * 8 for _ in _texts]

    with pytest.raises(EmbeddingError, match="dimension"):
        ingest_approved_index(session_factory=session_factory, embed_fn=short)

    session = session_factory()
    try:
        assert get_active_version(session) is not None
        assert (
            session.scalar(
                select(func.count()).select_from(RagIndexVersion).where(
                    RagIndexVersion.status == IndexVersionStatus.FAILED
                )
            )
            == 1
        )
    finally:
        session.close()


def test_db_failure_does_not_activate(session_factory: sessionmaker[Session]) -> None:
    class BoomSession:
        def get(self, *_a, **_k):  # noqa: ANN001
            raise IndexLifecycleError("database unavailable", code="db_unavailable")

        def rollback(self) -> None:
            return None

        def close(self) -> None:
            return None

        def commit(self) -> None:
            return None

        def add(self, *_a, **_k) -> None:  # noqa: ANN001
            raise IndexLifecycleError("database unavailable", code="db_unavailable")

        def flush(self) -> None:
            raise IndexLifecycleError("database unavailable", code="db_unavailable")

        def scalar(self, *_a, **_k):  # noqa: ANN001
            return 0

    def factory() -> BoomSession:
        return BoomSession()

    with pytest.raises(IndexLifecycleError, match="database"):
        ingest_approved_index(session_factory=factory, embed_fn=_embed)  # type: ignore[arg-type]
