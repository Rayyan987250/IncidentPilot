"""Write a building snapshot's documents and chunks. No LlamaIndex DDL."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.rag.errors import IndexLifecycleError
from app.rag.ingestion.registry import EXPECTED_DOCUMENT_COUNT
from app.rag.persistence.lifecycle import mark_validated
from app.rag.persistence.models import EMBEDDING_DIMENSION, RagChunk, RagDocument, RagIndexVersion
from app.schemas.rag import ApprovedDocument, DocumentChunk


def persist_documents(
    session: Session,
    version_id: uuid.UUID,
    documents: tuple[ApprovedDocument, ...],
) -> dict[str, uuid.UUID]:
    ids: dict[str, uuid.UUID] = {}
    for document in documents:
        row = RagDocument(
            index_version_id=version_id,
            document_id=document.document_id,
            title=document.title,
            source_path=document.source_path,
            document_type=document.document_type,
            service=list(document.service),
            environment=list(document.environment),
            source_hash="0" * 64,
            normalized_content_hash="0" * 64,
            extra_metadata={"version": document.frontmatter.version},
        )
        # hashes filled from first chunk of that document by caller if needed
        session.add(row)
        session.flush()
        ids[document.document_id] = row.id
    return ids


def persist_chunks(
    session: Session,
    document_row_ids: dict[str, uuid.UUID],
    chunks: list[DocumentChunk],
    vectors: list[list[float]],
) -> None:
    if len(chunks) != len(vectors):
        raise IndexLifecycleError("chunk/vector count mismatch", code="persist_mismatch")
    by_doc: dict[str, DocumentChunk] = {}
    for chunk in chunks:
        by_doc.setdefault(chunk.document_id, chunk)
    for document_id, sample in by_doc.items():
        row = session.get(RagDocument, document_row_ids[document_id])
        if row is None:
            raise IndexLifecycleError(f"missing document row {document_id}")
        row.source_hash = sample.source_hash
        row.normalized_content_hash = sample.normalized_content_hash
    for chunk, vector in zip(chunks, vectors, strict=True):
        session.add(
            RagChunk(
                rag_document_id=document_row_ids[chunk.document_id],
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                content_hash=chunk.content_hash,
                token_count=chunk.token_count,
                section_title=chunk.section_title,
                heading_path=list(chunk.heading_path),
                source_start_line=chunk.source_start_line,
                source_end_line=chunk.source_end_line,
                embedding=vector,
            )
        )
    session.flush()


def validate_candidate_index(session: Session, version_id: uuid.UUID) -> RagIndexVersion:
    version = session.get(RagIndexVersion, version_id, with_for_update=True)
    if version is None:
        raise IndexLifecycleError("index version not found", code="version_not_found")
    documents = session.scalars(
        select(RagDocument).where(RagDocument.index_version_id == version_id)
    ).all()
    if len(documents) != EXPECTED_DOCUMENT_COUNT:
        raise IndexLifecycleError(
            f"candidate has {len(documents)} documents, expected {EXPECTED_DOCUMENT_COUNT}",
            code="candidate_incomplete",
        )
    chunk_count = 0
    for document in documents:
        rows = session.scalars(
            select(RagChunk).where(RagChunk.rag_document_id == document.id)
        ).all()
        if not rows:
            raise IndexLifecycleError(
                f"{document.document_id} has no chunks",
                code="candidate_incomplete",
            )
        for row in rows:
            if row.embedding is None:
                raise IndexLifecycleError(
                    f"{document.document_id} chunk {row.chunk_index} missing embedding",
                    code="candidate_incomplete",
                )
            if len(row.embedding) != EMBEDDING_DIMENSION:
                raise IndexLifecycleError(
                    "stored embedding dimension mismatch",
                    code="incompatible_embedding_dimension",
                )
            chunk_count += 1
    version.document_count = len(documents)
    version.chunk_count = chunk_count
    return mark_validated(session, version_id)
