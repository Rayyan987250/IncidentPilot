"""Alembic-owned RAG tables. LlamaIndex must not auto-DDL these."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

EMBEDDING_DIMENSION = 768
DISTANCE_METRIC_COSINE = "cosine"


class IndexVersionStatus(str, enum.Enum):
    BUILDING = "building"
    VALIDATED = "validated"
    ACTIVE = "active"
    RETIRED = "retired"
    FAILED = "failed"


class IngestionRunStatus(str, enum.Enum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RagIndexVersion(Base):
    __tablename__ = "rag_index_versions"
    __table_args__ = (
        UniqueConstraint("version_number", name="uq_rag_index_versions_number"),
        Index(
            "uq_rag_index_versions_one_active",
            "status",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        CheckConstraint("embedding_dimension > 0", name="ck_rag_index_dimension_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[IndexVersionStatus] = mapped_column(
        Enum(
            IndexVersionStatus,
            name="rag_index_status",
            native_enum=True,
            values_callable=lambda items: [item.value for item in items],
        ),
        nullable=False,
        default=IndexVersionStatus.BUILDING,
    )
    embedding_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_model_digest: Mapped[str | None] = mapped_column(String(128))
    embedding_dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding_config_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    input_template: Mapped[str] = mapped_column(Text, nullable=False, default="")
    normalization_config: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    distance_metric: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DISTANCE_METRIC_COSINE
    )
    chunking_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    chunking_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False)
    registry_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    documents: Mapped[list[RagDocument]] = relationship(back_populates="index_version")


class RagDocument(Base):
    __tablename__ = "rag_documents"
    __table_args__ = (
        UniqueConstraint("index_version_id", "document_id", name="uq_rag_documents_version_doc"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    index_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rag_index_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    document_type: Mapped[str] = mapped_column(String(64), nullable=False)
    service: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    environment: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    index_version: Mapped[RagIndexVersion] = relationship(back_populates="documents")
    chunks: Mapped[list[RagChunk]] = relationship(back_populates="document")


class RagChunk(Base):
    __tablename__ = "rag_chunks"
    __table_args__ = (
        UniqueConstraint("rag_document_id", "chunk_index", name="uq_rag_chunks_doc_index"),
        Index("ix_rag_chunks_fts_gin", "fts", postgresql_using="gin"),
        Index(
            "ix_rag_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    rag_document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rag_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    section_title: Mapped[str] = mapped_column(Text, nullable=False, default="")
    heading_path: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    source_start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    source_end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_DIMENSION), nullable=True
    )
    fts: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('simple', content)", persisted=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    document: Mapped[RagDocument] = relationship(back_populates="chunks")


class RagIngestionRun(Base):
    __tablename__ = "rag_ingestion_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    index_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("rag_index_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[IngestionRunStatus] = mapped_column(
        Enum(
            IngestionRunStatus,
            name="rag_ingestion_status",
            native_enum=True,
            values_callable=lambda items: [item.value for item in items],
        ),
        nullable=False,
        default=IngestionRunStatus.RUNNING,
    )
    trigger_source: Mapped[str] = mapped_column(String(64), nullable=False, default="cli")
    registry_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    registry_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    discovered_document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_details: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
