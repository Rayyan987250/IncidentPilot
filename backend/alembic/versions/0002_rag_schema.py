"""RAG snapshot tables, HNSW, and FTS GIN.

Revision ID: 0002_rag_schema
Revises: 0001_enable_pgvector
Create Date: 2026-12-24

Vector dimension is 768 from the Phase 0 EmbeddingGemma measurement.
HNSW parameters (m=16, ef_construction=64) are Phase 3 defaults.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_rag_schema"
down_revision: str | None = "0001_enable_pgvector"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE TYPE rag_index_status AS ENUM (
            'building', 'validated', 'active', 'retired', 'failed'
        )
    """)
    op.execute("""
        CREATE TYPE rag_ingestion_status AS ENUM (
            'running', 'succeeded', 'failed', 'cancelled'
        )
    """)
    op.execute("""
        CREATE TABLE rag_index_versions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            version_number INTEGER NOT NULL,
            status rag_index_status NOT NULL,
            embedding_provider VARCHAR(64) NOT NULL,
            embedding_model VARCHAR(128) NOT NULL,
            embedding_model_digest VARCHAR(128),
            embedding_dimension INTEGER NOT NULL,
            embedding_config_fingerprint VARCHAR(64) NOT NULL,
            input_template TEXT NOT NULL DEFAULT '',
            normalization_config VARCHAR(128) NOT NULL DEFAULT '',
            distance_metric VARCHAR(32) NOT NULL DEFAULT 'cosine',
            chunking_strategy VARCHAR(64) NOT NULL,
            chunking_config JSONB NOT NULL DEFAULT '{}'::jsonb,
            pipeline_version VARCHAR(64) NOT NULL,
            registry_hash VARCHAR(64) NOT NULL,
            document_count INTEGER NOT NULL DEFAULT 0,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            activated_at TIMESTAMPTZ,
            retired_at TIMESTAMPTZ,
            CONSTRAINT uq_rag_index_versions_number UNIQUE (version_number),
            CONSTRAINT ck_rag_index_dimension_positive CHECK (embedding_dimension > 0)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_rag_index_versions_one_active
        ON rag_index_versions (status)
        WHERE status = 'active'
    """)
    op.execute("""
        CREATE TABLE rag_documents (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            index_version_id UUID NOT NULL
                REFERENCES rag_index_versions (id) ON DELETE CASCADE,
            document_id VARCHAR(128) NOT NULL,
            title TEXT NOT NULL,
            source_path TEXT NOT NULL,
            document_type VARCHAR(64) NOT NULL,
            service JSONB NOT NULL DEFAULT '[]'::jsonb,
            environment JSONB NOT NULL DEFAULT '[]'::jsonb,
            source_hash VARCHAR(64) NOT NULL,
            normalized_content_hash VARCHAR(64) NOT NULL,
            extra_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_rag_documents_version_doc
                UNIQUE (index_version_id, document_id)
        )
    """)
    op.execute("""
        CREATE TABLE rag_chunks (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            rag_document_id UUID NOT NULL
                REFERENCES rag_documents (id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            content_hash VARCHAR(64) NOT NULL,
            token_count INTEGER NOT NULL,
            section_title TEXT NOT NULL DEFAULT '',
            heading_path JSONB NOT NULL DEFAULT '[]'::jsonb,
            source_start_line INTEGER NOT NULL,
            source_end_line INTEGER NOT NULL,
            embedding vector(768),
            fts tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_rag_chunks_doc_index UNIQUE (rag_document_id, chunk_index)
        )
    """)
    op.execute("CREATE INDEX ix_rag_chunks_fts_gin ON rag_chunks USING gin (fts)")
    op.execute("""
        CREATE INDEX ix_rag_chunks_embedding_hnsw
        ON rag_chunks
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
    """)
    op.execute("""
        CREATE TABLE rag_ingestion_runs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            index_version_id UUID
                REFERENCES rag_index_versions (id) ON DELETE SET NULL,
            status rag_ingestion_status NOT NULL,
            trigger_source VARCHAR(64) NOT NULL DEFAULT 'cli',
            registry_hash VARCHAR(64) NOT NULL DEFAULT '',
            registry_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
            discovered_document_count INTEGER NOT NULL DEFAULT 0,
            processed_document_count INTEGER NOT NULL DEFAULT 0,
            failed_document_count INTEGER NOT NULL DEFAULT 0,
            created_chunk_count INTEGER NOT NULL DEFAULT 0,
            error_details TEXT,
            started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            completed_at TIMESTAMPTZ
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS rag_ingestion_runs")
    op.execute("DROP TABLE IF EXISTS rag_chunks")
    op.execute("DROP TABLE IF EXISTS rag_documents")
    op.execute("DROP TABLE IF EXISTS rag_index_versions")
    op.execute("DROP TYPE IF EXISTS rag_ingestion_status")
    op.execute("DROP TYPE IF EXISTS rag_index_status")
