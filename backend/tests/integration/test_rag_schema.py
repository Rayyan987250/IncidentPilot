"""Phase 3: PostgreSQL schema and snapshot lifecycle. Skips if DB is down."""

from __future__ import annotations

import uuid

import pytest
from app.core.config import get_settings
from app.rag.errors import IndexLifecycleError
from app.rag.persistence.lifecycle import (
    activate_version,
    create_building_version,
    mark_validated,
    rollback_to_retired,
    start_ingestion_run,
)
from app.rag.persistence.models import (
    EMBEDDING_DIMENSION,
    IndexVersionStatus,
    RagChunk,
    RagDocument,
    RagIndexVersion,
)
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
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


_TRUNCATE = text(
    "TRUNCATE rag_ingestion_runs, rag_chunks, rag_documents, rag_index_versions CASCADE"
)


@pytest.fixture
def db() -> Session:
    engine = _engine()
    SessionLocal = sessionmaker(engine, expire_on_commit=False)
    session = SessionLocal()
    session.execute(_TRUNCATE)
    session.commit()
    try:
        yield session
        session.rollback()
        session.execute(_TRUNCATE)
        session.commit()
    finally:
        session.close()
        engine.dispose()


def _new_version(session: Session, digest: str = "fp") -> RagIndexVersion:
    return create_building_version(
        session,
        embedding_provider="ollama",
        embedding_model="embeddinggemma",
        embedding_dimension=EMBEDDING_DIMENSION,
        embedding_config_fingerprint=digest,
        chunking_strategy="hierarchical_markdown_v1",
        pipeline_version="rag-phase4",
        registry_hash="abc",
    )


def test_rag_tables_exist(db: Session) -> None:
    names = set(inspect(db.get_bind()).get_table_names())
    assert {
        "rag_index_versions",
        "rag_documents",
        "rag_chunks",
        "rag_ingestion_runs",
    } <= names


def test_candidate_creation_and_unique_document(db: Session) -> None:
    version = _new_version(db)
    db.flush()
    doc = RagDocument(
        index_version_id=version.id,
        document_id="ARC-TEST-001",
        title="T",
        source_path="data/documents/architecture/x.md",
        document_type="architecture",
        source_hash="a",
        normalized_content_hash="b",
    )
    db.add(doc)
    db.flush()
    db.add(
        RagChunk(
            rag_document_id=doc.id,
            chunk_index=0,
            content="hello world",
            content_hash="c",
            token_count=2,
            source_start_line=1,
            source_end_line=1,
        )
    )
    db.flush()
    fts = db.scalar(select(RagChunk.fts).where(RagChunk.rag_document_id == doc.id))
    assert fts is not None
    dup = RagDocument(
        index_version_id=version.id,
        document_id="ARC-TEST-001",
        title="dup",
        source_path="data/documents/architecture/x.md",
        document_type="architecture",
        source_hash="a",
        normalized_content_hash="b",
    )
    db.add(dup)
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_one_active_version_and_activation(db: Session) -> None:
    first = _new_version(db, digest="one")
    db.flush()
    mark_validated(db, first.id)
    activate_version(db, first.id)
    db.flush()
    second = _new_version(db, digest="two")
    db.flush()
    mark_validated(db, second.id)
    activate_version(db, second.id)
    db.flush()
    db.refresh(first)
    db.refresh(second)
    assert first.status == IndexVersionStatus.RETIRED
    assert second.status == IndexVersionStatus.ACTIVE
    actives = db.scalars(
        select(RagIndexVersion).where(RagIndexVersion.status == IndexVersionStatus.ACTIVE)
    ).all()
    assert len(actives) == 1


def test_failed_activation_preserves_active(db: Session) -> None:
    first = _new_version(db, digest="keep")
    db.flush()
    mark_validated(db, first.id)
    activate_version(db, first.id)
    db.commit()
    first_id = first.id
    building = _new_version(db, digest="bad")
    db.flush()
    with pytest.raises(IndexLifecycleError):
        activate_version(db, building.id)
    db.rollback()
    still = db.get(RagIndexVersion, first_id)
    assert still is not None
    assert still.status == IndexVersionStatus.ACTIVE


def test_rollback_to_retired(db: Session) -> None:
    a = _new_version(db, digest="a")
    db.flush()
    mark_validated(db, a.id)
    activate_version(db, a.id)
    b = _new_version(db, digest="b")
    db.flush()
    mark_validated(db, b.id)
    activate_version(db, b.id)
    db.flush()
    rollback_to_retired(db, a.id)
    db.flush()
    db.refresh(a)
    db.refresh(b)
    assert a.status == IndexVersionStatus.ACTIVE
    assert b.status == IndexVersionStatus.RETIRED


def test_wrong_dimension_rejected(db: Session) -> None:
    with pytest.raises(IndexLifecycleError, match="embedding_dimension"):
        create_building_version(
            db,
            embedding_provider="ollama",
            embedding_model="nomic-embed-text",
            embedding_dimension=768 + 1,
            embedding_config_fingerprint="x",
            chunking_strategy="hierarchical_markdown_v1",
            pipeline_version="rag-phase4",
            registry_hash="abc",
        )


def test_failed_run_without_version_remains(db: Session) -> None:
    from app.rag.persistence.lifecycle import mark_run_failed
    from app.rag.persistence.models import IngestionRunStatus

    run = start_ingestion_run(db, registry_hash="abc", trigger_source="test")
    db.flush()
    mark_run_failed(db, run, "boom")
    db.flush()
    assert run.status == IngestionRunStatus.FAILED
    assert run.index_version_id is None


def test_snapshot_isolation_between_versions(db: Session) -> None:
    v1 = _new_version(db, digest="s1")
    v2 = _new_version(db, digest="s2")
    db.flush()
    d1 = RagDocument(
        index_version_id=v1.id,
        document_id="ARC-TEST-001",
        title="v1",
        source_path="data/documents/architecture/x.md",
        document_type="architecture",
        source_hash="1",
        normalized_content_hash="1",
    )
    d2 = RagDocument(
        index_version_id=v2.id,
        document_id="ARC-TEST-001",
        title="v2",
        source_path="data/documents/architecture/x.md",
        document_type="architecture",
        source_hash="2",
        normalized_content_hash="2",
    )
    db.add_all([d1, d2])
    db.flush()
    assert d1.id != d2.id
    assert d1.index_version_id != d2.index_version_id


def test_chunk_unique_index(db: Session) -> None:
    version = _new_version(db, digest="cu")
    db.flush()
    doc = RagDocument(
        index_version_id=version.id,
        document_id="ARC-TEST-002",
        title="T",
        source_path="data/documents/architecture/y.md",
        document_type="architecture",
        source_hash="a",
        normalized_content_hash="b",
    )
    db.add(doc)
    db.flush()
    db.add(
        RagChunk(
            rag_document_id=doc.id,
            chunk_index=0,
            content="a",
            content_hash="h",
            token_count=1,
            source_start_line=1,
            source_end_line=1,
        )
    )
    db.flush()
    db.add(
        RagChunk(
            rag_document_id=doc.id,
            chunk_index=0,
            content="b",
            content_hash="i",
            token_count=1,
            source_start_line=1,
            source_end_line=1,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_fk_rejects_unknown_version(db: Session) -> None:
    db.add(
        RagDocument(
            index_version_id=uuid.uuid4(),
            document_id="ARC-TEST-003",
            title="T",
            source_path="data/documents/architecture/z.md",
            document_type="architecture",
            source_hash="a",
            normalized_content_hash="b",
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
