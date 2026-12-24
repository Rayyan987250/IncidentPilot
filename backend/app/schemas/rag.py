"""RAG domain contracts (Phase 1). Retrieval/context types belong to later phases."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class RegistryEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    document_id: str
    path: str
    document_type: str
    informed_by: tuple[str, ...] = ()


class DocumentFrontmatter(BaseModel):
    model_config = ConfigDict(frozen=True)

    document_id: str
    title: str
    document_type: str
    status: str
    service: tuple[str, ...] = ()
    environment: tuple[str, ...] = ()
    version: str | None = None
    knowledge_class: str | None = None
    tags: tuple[str, ...] = ()
    related_documents: tuple[str, ...] = ()
    informed_by: tuple[str, ...] = ()


class ApprovedDocument(BaseModel):
    """A registry-eligible document with validated frontmatter. No chunking yet."""

    model_config = ConfigDict(frozen=True)

    document_id: str
    title: str
    document_type: str
    source_path: str
    absolute_path: Path
    service: tuple[str, ...] = ()
    environment: tuple[str, ...] = ()
    frontmatter: DocumentFrontmatter
    registry_entry: RegistryEntry


class RegistrySnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    rag_root: str
    exclude_from_rag: tuple[str, ...]
    registry_hash: str
    document_count: int
    entries: tuple[RegistryEntry, ...] = Field(min_length=1)


class DocumentChunk(BaseModel):
    """Original citation text plus enriched embedding input. No vectors yet."""

    model_config = ConfigDict(frozen=True)

    document_id: str
    document_type: str
    title: str
    source_path: str
    service: tuple[str, ...] = ()
    environment: tuple[str, ...] = ()
    chunk_index: int
    content: str
    embedding_input: str
    token_count: int
    embedding_input_token_count: int
    section_title: str
    heading_path: tuple[str, ...] = ()
    source_start_line: int
    source_end_line: int
    content_hash: str
    source_hash: str
    normalized_content_hash: str
    chunking_strategy: str


class RetrievalFilters(BaseModel):
    model_config = ConfigDict(frozen=True)

    document_type: str | None = None
    service: str | None = None
    environment: str | None = None


class RetrievedChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk_id: str
    document_id: str
    title: str
    document_type: str
    source_path: str
    content: str
    section_title: str
    heading_path: tuple[str, ...] = ()
    chunk_index: int
    source_start_line: int
    source_end_line: int
    rank: int
    dense_rank: int | None = None
    keyword_rank: int | None = None
    fusion_score: float
    index_version_id: str
    index_version_number: int


class RetrievalResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    query: str
    index_version_id: str
    index_version_number: int
    chunks: tuple[RetrievedChunk, ...]
    dense_candidate_count: int
    keyword_candidate_count: int
    fused_candidate_count: int
    status: str
    dense_error: str | None = None
    keyword_error: str | None = None


class RetrievalTrace(BaseModel):
    """Stage lists for evaluation. Ordinary callers use RetrievalResult only."""

    model_config = ConfigDict(frozen=True)

    result: RetrievalResult
    dense_document_ids: tuple[str, ...]
    keyword_document_ids: tuple[str, ...]
    fused_document_ids: tuple[str, ...]


class KnowledgeCitation(BaseModel):
    """Application-owned source metadata. The chat model must not invent these fields."""

    model_config = ConfigDict(frozen=True)

    citation_id: str
    document_id: str
    title: str
    document_type: str
    source_path: str
    section_title: str
    heading_path: tuple[str, ...] = ()
    chunk_id: str
    chunk_index: int
    source_start_line: int
    source_end_line: int
    index_version_id: str
    index_version_number: int


class RejectedChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk_id: str
    document_id: str
    original_rank: int
    reason: str


class ContextPassage(BaseModel):
    model_config = ConfigDict(frozen=True)

    citation_id: str
    content: str
    relevance: str
    reranker_id: str
    reranker_score: float | None = None
    original_rank: int
    final_rank: int
    fusion_score: float
    citation: KnowledgeCitation


class KnowledgeContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    query: str
    status: str
    index_version_id: str
    index_version_number: int
    reranker_id: str
    passages: tuple[ContextPassage, ...]
    citations: tuple[KnowledgeCitation, ...]
    rejected: tuple[RejectedChunk, ...]
    token_count: int
    target_tokens: int
    max_tokens: int
    conflicts_preserved: bool
    untrusted_content: bool = True
    assembled_text: str
