"""Document ingestion pipeline."""

from app.rag.ingestion.chunking import chunk_approved_documents, chunk_document
from app.rag.ingestion.registry import load_approved_documents, load_registry

__all__ = [
    "chunk_approved_documents",
    "chunk_document",
    "load_approved_documents",
    "load_registry",
]
