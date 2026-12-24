"""Allowlisted retrieval metadata filters. No automatic service narrowing."""

from __future__ import annotations

from app.rag.errors import RetrievalError
from app.rag.ingestion.registry import (
    ALLOWED_DOCUMENT_TYPES,
    ALLOWED_ENVIRONMENTS,
    ALLOWED_SERVICES,
)
from app.schemas.rag import RetrievalFilters


def validate_filters(filters: RetrievalFilters | None) -> RetrievalFilters:
    resolved = filters or RetrievalFilters()
    if resolved.document_type is not None and resolved.document_type not in ALLOWED_DOCUMENT_TYPES:
        raise RetrievalError(
            f"document_type is not in the allowlist: {resolved.document_type}",
            code="invalid_filter",
        )
    if resolved.service is not None and resolved.service not in ALLOWED_SERVICES:
        raise RetrievalError(
            f"service is not in the allowlist: {resolved.service}",
            code="invalid_filter",
        )
    if resolved.environment is not None and resolved.environment not in ALLOWED_ENVIRONMENTS:
        raise RetrievalError(
            f"environment is not in the allowlist: {resolved.environment}",
            code="invalid_filter",
        )
    return resolved
