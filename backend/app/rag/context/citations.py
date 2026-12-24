"""Validate [K#] knowledge citations. EVD-* is telemetry, not RAG."""

from __future__ import annotations

import re

from app.rag.errors import ContextError
from app.schemas.rag import KnowledgeContext

_CITATION_RE = re.compile(r"^K([1-9]\d*)$")
_ALLOWED_PREFIX = "data/documents/"


def citation_label(citation_id: str) -> str:
    return f"[{citation_id}]"


def validate_citations(context: KnowledgeContext) -> None:
    seen: set[str] = set()
    for index, citation in enumerate(context.citations, start=1):
        match = _CITATION_RE.fullmatch(citation.citation_id)
        if match is None:
            raise ContextError(
                f"invalid knowledge citation id {citation.citation_id!r}",
                code="citation_invalid",
            )
        expected = f"K{index}"
        if citation.citation_id != expected:
            raise ContextError(
                f"citations must be sequential {expected}, got {citation.citation_id}",
                code="citation_invalid",
            )
        if citation.citation_id.startswith("EVD"):
            raise ContextError("knowledge citations cannot use EVD-* ids", code="citation_invalid")
        if citation.citation_id in seen:
            raise ContextError("duplicate citation id", code="citation_invalid")
        seen.add(citation.citation_id)
        if not citation.document_id or not citation.chunk_id:
            raise ContextError("citation missing document or chunk id", code="citation_invalid")
        if not citation.source_path.startswith(_ALLOWED_PREFIX):
            raise ContextError(
                "citation source_path is outside the RAG corpus",
                code="citation_invalid",
            )
        if ".." in citation.source_path:
            raise ContextError(
                "citation source_path must not traverse",
                code="citation_invalid",
            )
        passage = context.passages[index - 1]
        if passage.citation_id != citation.citation_id:
            raise ContextError("passage/citation id mismatch", code="citation_invalid")
        if passage.citation != citation:
            raise ContextError("passage citation metadata mismatch", code="citation_invalid")
    if len(context.passages) != len(context.citations):
        raise ContextError("passage and citation counts differ", code="citation_invalid")
