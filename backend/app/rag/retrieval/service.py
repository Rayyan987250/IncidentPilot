"""Hybrid retrieval against the active snapshot only."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import SyncSessionLocal
from app.rag.errors import EmbeddingError, RetrievalError
from app.rag.ingestion.embeddings import embed_query
from app.rag.persistence.lifecycle import get_active_version
from app.rag.persistence.models import EMBEDDING_DIMENSION, RagChunk, RagIndexVersion
from app.rag.retrieval.filters import validate_filters
from app.rag.retrieval.rrf import fuse_ranks
from app.rag.retrieval.search import dense_search, keyword_search
from app.schemas.rag import RetrievalFilters, RetrievalResult, RetrievalTrace, RetrievedChunk

QueryEmbedFn = Callable[[str], list[float]]
DenseSearchFn = Callable[..., list[RagChunk]]
KeywordSearchFn = Callable[..., list[RagChunk]]


def _require_query(query: str) -> str:
    text = query.strip()
    if not text:
        raise RetrievalError("query must not be empty", code="empty_query")
    if len(text) > 2000:
        raise RetrievalError("query exceeds 2000 characters", code="empty_query")
    return text


def _to_retrieved(
    chunk: RagChunk,
    *,
    version: RagIndexVersion,
    rank: int,
    dense_rank: int | None,
    keyword_rank: int | None,
    fusion_score: float,
) -> RetrievedChunk:
    document = chunk.document
    return RetrievedChunk(
        chunk_id=str(chunk.id),
        document_id=document.document_id,
        title=document.title,
        document_type=document.document_type,
        source_path=document.source_path,
        content=chunk.content,
        section_title=chunk.section_title,
        heading_path=tuple(chunk.heading_path or ()),
        chunk_index=chunk.chunk_index,
        source_start_line=chunk.source_start_line,
        source_end_line=chunk.source_end_line,
        rank=rank,
        dense_rank=dense_rank,
        keyword_rank=keyword_rank,
        fusion_score=fusion_score,
        index_version_id=str(version.id),
        index_version_number=version.version_number,
    )


def retrieve_with_trace(
    query: str,
    *,
    filters: RetrievalFilters | None = None,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    embed_query_fn: QueryEmbedFn | None = None,
    dense_search_fn: DenseSearchFn = dense_search,
    keyword_search_fn: KeywordSearchFn = keyword_search,
) -> RetrievalTrace:
    from app.observability.events import rag_event
    from app.observability.metrics import record_candidates, record_request
    from app.observability.tracing import query_attrs, rag_span

    cfg = settings or get_settings()
    text = _require_query(query)
    resolved = validate_filters(filters)
    factory = session_factory or SyncSessionLocal
    embed = embed_query_fn or (lambda q: embed_query(q, settings=cfg))
    started = time.perf_counter()

    session = factory()
    try:
        with rag_span("rag.retrieve", query_attrs(text)):
            version = get_active_version(session)
            if version is None:
                raise RetrievalError(
                    "no active RAG index",
                    code="no_active_index",
                    status_code=503,
                )
            if version.embedding_dimension != EMBEDDING_DIMENSION:
                raise RetrievalError(
                    "active index embedding dimension is incompatible",
                    code="incompatible_embedding_dimension",
                    status_code=409,
                )
            try:
                with rag_span("rag.embed_query", {"rag.role": "query"}):
                    vector = embed(text)
            except EmbeddingError as exc:
                raise RetrievalError(
                    str(exc),
                    code="ollama_unavailable",
                    status_code=502,
                ) from exc
            if len(vector) != version.embedding_dimension:
                raise RetrievalError(
                    "query embedding dimension does not match the active index",
                    code="incompatible_embedding_dimension",
                    status_code=409,
                )

            dense_error: str | None = None
            keyword_error: str | None = None
            dense_chunks: list[RagChunk] = []
            keyword_chunks: list[RagChunk] = []
            try:
                with rag_span(
                    "rag.dense_search",
                    {"rag.limit": cfg.rag_dense_candidate_count},
                ):
                    dense_chunks = dense_search_fn(
                        session,
                        version_id=version.id,
                        query_vector=vector,
                        filters=resolved,
                        limit=cfg.rag_dense_candidate_count,
                    )
            except Exception as exc:
                dense_error = f"{type(exc).__name__}: {exc}"
            try:
                with rag_span(
                    "rag.keyword_search",
                    {"rag.limit": cfg.rag_keyword_candidate_count},
                ):
                    keyword_chunks = keyword_search_fn(
                        session,
                        version_id=version.id,
                        query=text,
                        filters=resolved,
                        limit=cfg.rag_keyword_candidate_count,
                    )
            except Exception as exc:
                keyword_error = f"{type(exc).__name__}: {exc}"

            if dense_error and keyword_error:
                raise RetrievalError(
                    "dense and keyword retrieval both failed",
                    code="retrieval_failed",
                    status_code=502,
                )

            by_id: dict[UUID, RagChunk] = {c.id: c for c in dense_chunks}
            by_id.update({c.id: c for c in keyword_chunks})
            with rag_span(
                "rag.rrf_fusion",
                {"rag.rrf_k": cfg.rag_rrf_k, "rag.top_n": cfg.rag_fused_top_k},
            ):
                fused = fuse_ranks(
                    [c.id for c in dense_chunks],
                    [c.id for c in keyword_chunks],
                    k=cfg.rag_rrf_k,
                    top_n=cfg.rag_fused_top_k,
                )
            retrieved: list[RetrievedChunk] = []
            for rank, hit in enumerate(fused, start=1):
                chunk = by_id[hit.chunk_id]
                retrieved.append(
                    _to_retrieved(
                        chunk,
                        version=version,
                        rank=rank,
                        dense_rank=hit.dense_rank,
                        keyword_rank=hit.keyword_rank,
                        fusion_score=hit.score,
                    )
                )
            status = "ok"
            if dense_error or keyword_error:
                status = "degraded"
            elif not retrieved:
                status = "insufficient_context"
            result = RetrievalResult(
                query=text,
                index_version_id=str(version.id),
                index_version_number=version.version_number,
                chunks=tuple(retrieved),
                dense_candidate_count=len(dense_chunks),
                keyword_candidate_count=len(keyword_chunks),
                fused_candidate_count=len(retrieved),
                status=status,
                dense_error=dense_error,
                keyword_error=keyword_error,
            )
            record_candidates(branch="dense", count=len(dense_chunks))
            record_candidates(branch="keyword", count=len(keyword_chunks))
            record_candidates(branch="fused", count=len(retrieved))
            record_request(
                operation="retrieve",
                status=status,
                duration_s=time.perf_counter() - started,
            )
            rag_event(
                "rag.retrieve",
                status=status,
                index_version=str(version.id),
                dense_count=len(dense_chunks),
                keyword_count=len(keyword_chunks),
                fused_count=len(retrieved),
                query=text,
            )
            return RetrievalTrace(
                result=result,
                dense_document_ids=tuple(_unique_doc_ids(dense_chunks)),
                keyword_document_ids=tuple(_unique_doc_ids(keyword_chunks)),
                fused_document_ids=tuple(_unique_doc_ids_from_retrieved(retrieved)),
            )
    except RetrievalError as exc:
        record_request(
            operation="retrieve",
            status=exc.code,
            duration_s=time.perf_counter() - started,
        )
        rag_event("rag.retrieve", status="error", error_code=exc.code, query=text)
        raise
    except Exception as exc:
        record_request(
            operation="retrieve",
            status="db_unavailable",
            duration_s=time.perf_counter() - started,
        )
        raise RetrievalError(
            f"database retrieval failed: {type(exc).__name__}",
            code="db_unavailable",
            status_code=503,
        ) from exc
    finally:
        session.close()


def _unique_doc_ids(chunks: list[RagChunk]) -> list[str]:
    seen: list[str] = []
    for chunk in chunks:
        doc_id = chunk.document.document_id
        if doc_id not in seen:
            seen.append(doc_id)
    return seen


def _unique_doc_ids_from_retrieved(chunks: list[RetrievedChunk]) -> list[str]:
    seen: list[str] = []
    for chunk in chunks:
        if chunk.document_id not in seen:
            seen.append(chunk.document_id)
    return seen


def retrieve(
    query: str,
    *,
    filters: RetrievalFilters | None = None,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    embed_query_fn: QueryEmbedFn | None = None,
    dense_search_fn: DenseSearchFn = dense_search,
    keyword_search_fn: KeywordSearchFn = keyword_search,
) -> RetrievalResult:
    return retrieve_with_trace(
        query,
        filters=filters,
        settings=settings,
        session_factory=session_factory,
        embed_query_fn=embed_query_fn,
        dense_search_fn=dense_search_fn,
        keyword_search_fn=keyword_search_fn,
    ).result


async def retrieve_async(
    query: str,
    *,
    filters: RetrievalFilters | None = None,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    embed_query_fn: QueryEmbedFn | None = None,
    dense_search_fn: DenseSearchFn = dense_search,
    keyword_search_fn: KeywordSearchFn = keyword_search,
) -> RetrievalResult:
    """Keep pgvector/psycopg work off the FastAPI event loop."""
    return await asyncio.to_thread(
        retrieve,
        query,
        filters=filters,
        settings=settings,
        session_factory=session_factory,
        embed_query_fn=embed_query_fn,
        dense_search_fn=dense_search_fn,
        keyword_search_fn=keyword_search_fn,
    )
