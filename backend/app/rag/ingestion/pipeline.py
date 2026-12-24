"""Fail-closed ingest: one candidate, activate only after validation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import SyncSessionLocal
from app.rag.errors import EmbeddingError, IndexLifecycleError, RagError
from app.rag.ingestion.chunking import CHUNKING_STRATEGY, chunk_approved_documents
from app.rag.ingestion.embeddings import (
    EMBEDDING_PROVIDER,
    INPUT_TEMPLATE_ID,
    embed_texts,
    embedding_fingerprint,
    fetch_model_digest,
    validate_vectors,
)
from app.rag.ingestion.persist import persist_chunks, persist_documents, validate_candidate_index
from app.rag.ingestion.registry import load_approved_documents
from app.rag.ingestion.tokenize import (
    MAX_CHUNK_TOKENS,
    OVERLAP_TOKENS,
    TARGET_CHUNK_TOKENS,
    TOKENIZER_NAME,
)
from app.rag.persistence.lifecycle import (
    PIPELINE_VERSION,
    activate_version,
    create_building_version,
    get_active_version,
    mark_run_failed,
    mark_run_succeeded,
    start_ingestion_run,
)
from app.rag.persistence.models import (
    DISTANCE_METRIC_COSINE,
    EMBEDDING_DIMENSION,
    RagIndexVersion,
    RagIngestionRun,
)
from app.schemas.rag import DocumentChunk

EmbedFn = Callable[[Sequence[str]], list[list[float]]]


def _chunking_config() -> dict[str, Any]:
    return {
        "strategy": CHUNKING_STRATEGY,
        "target_tokens": TARGET_CHUNK_TOKENS,
        "max_tokens": MAX_CHUNK_TOKENS,
        "overlap_tokens": OVERLAP_TOKENS,
        "tokenizer": TOKENIZER_NAME,
    }


def embed_chunks(
    chunks: list[DocumentChunk],
    *,
    embed_fn: EmbedFn,
    batch_size: int,
) -> list[list[float]]:
    vectors: list[list[float]] = []
    if batch_size < 1:
        raise EmbeddingError("batch_size must be >= 1", code="invalid_batch_size")
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        try:
            part = embed_fn([c.embedding_input for c in batch])
        except EmbeddingError:
            raise
        except Exception as exc:
            failed_id = batch[0].document_id if batch else "unknown"
            raise EmbeddingError(
                f"embedding failed for {failed_id}: {exc}",
                code="embedding_failed",
            ) from exc
        part = validate_vectors(part, expected_count=len(batch))
        vectors.extend(part)
    if len(vectors) != len(chunks):
        raise EmbeddingError("incomplete embedding batch", code="embedding_count_mismatch")
    return vectors


def _fail_run(session_factory: sessionmaker[Session], run_id: UUID, message: str) -> None:
    session = session_factory()
    try:
        run = session.get(RagIngestionRun, run_id)
        if run is not None:
            mark_run_failed(session, run, message)
            session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ingest_approved_index(
    *,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    embed_fn: EmbedFn | None = None,
    activate: bool = True,
) -> dict[str, Any]:
    from app.observability.events import rag_event
    from app.observability.metrics import record_ingestion
    from app.observability.tracing import rag_span

    cfg = settings or get_settings()
    with rag_span("rag.ingest", {"rag.activate": activate}):
        try:
            result = _ingest_approved_index(
                settings=cfg,
                session_factory=session_factory,
                embed_fn=embed_fn,
                activate=activate,
            )
            record_ingestion(status="succeeded")
            rag_event(
                "rag.ingest",
                status="succeeded",
                index_version=result.get("version_id"),
                document_count=result.get("document_count"),
                chunk_count=result.get("chunk_count"),
                run_id=result.get("run_id"),
            )
            return result
        except Exception as exc:
            record_ingestion(status="failed")
            code = getattr(exc, "code", type(exc).__name__)
            rag_event("rag.ingest", status="failed", error_code=str(code))
            raise


def _ingest_approved_index(
    *,
    settings: Settings,
    session_factory: sessionmaker[Session] | None = None,
    embed_fn: EmbedFn | None = None,
    activate: bool = True,
) -> dict[str, Any]:
    cfg = settings
    factory = session_factory or SyncSessionLocal
    embed = embed_fn or (lambda texts: embed_texts(texts, settings=cfg))
    snapshot, documents = load_approved_documents()
    chunks = chunk_approved_documents(documents)
    digest = fetch_model_digest(cfg.ollama_embed_model, settings=cfg)
    fingerprint = embedding_fingerprint(model=cfg.ollama_embed_model, digest=digest)

    session = factory()
    try:
        version = create_building_version(
            session,
            embedding_provider=EMBEDDING_PROVIDER,
            embedding_model=cfg.ollama_embed_model,
            embedding_dimension=EMBEDDING_DIMENSION,
            embedding_config_fingerprint=fingerprint,
            embedding_model_digest=digest,
            chunking_strategy=CHUNKING_STRATEGY,
            pipeline_version=PIPELINE_VERSION,
            registry_hash=snapshot.registry_hash,
            input_template=INPUT_TEMPLATE_ID,
            normalization_config=TOKENIZER_NAME,
            distance_metric=DISTANCE_METRIC_COSINE,
            chunking_config=_chunking_config(),
        )
        run = start_ingestion_run(
            session,
            registry_hash=snapshot.registry_hash,
            trigger_source="cli",
            registry_snapshot=snapshot.model_dump(mode="json"),
            index_version_id=version.id,
        )
        run.discovered_document_count = len(documents)
        session.commit()
        version_id = version.id
        run_id = run.id
        previous_active_id = None
        previous = get_active_version(session)
        if previous is not None:
            previous_active_id = previous.id
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    session = factory()
    try:
        version = session.get(RagIndexVersion, version_id)
        run = session.get(RagIngestionRun, run_id)
        if version is None or run is None:
            raise IndexLifecycleError("ingestion rows missing after commit")
        doc_ids = persist_documents(session, version.id, documents)
        from app.observability.tracing import rag_span as _span

        with _span("rag.ingest.embed", {"rag.chunk_count": len(chunks)}):
            vectors = embed_chunks(chunks, embed_fn=embed, batch_size=cfg.rag_embed_batch_size)
        persist_chunks(session, doc_ids, chunks, vectors)
        validate_candidate_index(session, version.id)
        if activate:
            activate_version(session, version.id)
        run.processed_document_count = len(documents)
        run.failed_document_count = 0
        run.created_chunk_count = len(chunks)
        mark_run_succeeded(session, run)
        session.commit()
        session.refresh(version)
        return {
            "status": version.status.value,
            "version_id": str(version.id),
            "version_number": version.version_number,
            "run_id": str(run_id),
            "document_count": version.document_count,
            "chunk_count": version.chunk_count,
            "registry_hash": snapshot.registry_hash,
            "embedding_fingerprint": fingerprint,
            "previous_active_id": str(previous_active_id) if previous_active_id else None,
            "activated": activate,
        }
    except Exception as exc:
        session.rollback()
        message = str(exc)
        if isinstance(exc, RagError):
            message = f"{exc.code}: {exc}"
        _fail_run(factory, run_id, message)
        raise
    finally:
        session.close()
