"""Structured RAG logs. IDs and counts only — no corpus dumps, no secrets."""

from __future__ import annotations

from typing import Any

import structlog

from app.observability.redact import fingerprint_text, preview, redact
from app.observability.tracing import current_trace_id

_log = structlog.get_logger("incidentpilot.rag")

_FORBIDDEN_KEYS = frozenset(
    {
        "password",
        "secret",
        "token",
        "api_key",
        "database_url",
        "database_url_sync",
        "content",
        "assembled_text",
        "embedding",
        "vector",
    }
)


def rag_event(event: str, **fields: Any) -> None:
    safe: dict[str, Any] = {"event_name": event, "trace_id": current_trace_id()}
    for key, value in fields.items():
        if key in _FORBIDDEN_KEYS or value is None:
            continue
        if key == "query":
            safe["query_fingerprint"] = fingerprint_text(str(value))
            safe["query_preview"] = preview(str(value))
            continue
        if isinstance(value, str):
            safe[key] = preview(redact(value), limit=200)
        elif isinstance(value, (int, float, bool)):
            safe[key] = value
        else:
            safe[key] = preview(redact(str(value)), limit=200)
    _log.info("rag_event", **safe)
