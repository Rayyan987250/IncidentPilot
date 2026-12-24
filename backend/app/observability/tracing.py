"""Explicit RAG spans. Phoenix register stays auto_instrument=False."""

from __future__ import annotations

import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

from app.observability.redact import fingerprint_text, preview, redact

TRACER_NAME = "incidentpilot.rag"
INVESTIGATION_TRACER_NAME = "incidentpilot.investigation"
_instrumented = False


def get_tracer() -> trace.Tracer:
    return trace.get_tracer(TRACER_NAME)


def get_investigation_tracer() -> trace.Tracer:
    return trace.get_tracer(INVESTIGATION_TRACER_NAME)


def current_trace_id() -> str | None:
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if not ctx.is_valid:
        return None
    return format(ctx.trace_id, "032x")


def instrument_llama_index(*, hide_prompts: bool = True) -> bool:
    """OpenInference LlamaIndex instrumentor. Idempotent. Not phoenix auto_instrument."""
    global _instrumented
    if _instrumented:
        return False
    try:
        from openinference.instrumentation import TraceConfig
        from openinference.instrumentation.llama_index import LlamaIndexInstrumentor
    except Exception:
        return False
    config = TraceConfig(hide_inputs=hide_prompts, hide_outputs=hide_prompts)
    LlamaIndexInstrumentor().instrument(config=config)
    _instrumented = True
    return True


def reset_instrumentation_for_tests() -> None:
    global _instrumented
    _instrumented = False


@contextmanager
def rag_span(name: str, attributes: Mapping[str, Any] | None = None) -> Iterator[Span]:
    with _span(get_tracer(), name, attributes) as span:
        yield span


@contextmanager
def app_span(name: str, attributes: Mapping[str, Any] | None = None) -> Iterator[Span]:
    with _span(get_investigation_tracer(), name, attributes) as span:
        yield span


@contextmanager
def _span(
    tracer: trace.Tracer,
    name: str,
    attributes: Mapping[str, Any] | None = None,
) -> Iterator[Span]:
    started = time.perf_counter()
    with tracer.start_as_current_span(name) as span:
        if attributes:
            _set_attrs(span, attributes)
        try:
            yield span
            span.set_status(Status(StatusCode.OK))
        except Exception as exc:
            span.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            code = getattr(exc, "code", None)
            if isinstance(code, str):
                span.set_attribute("error.code", code)
            span.set_attribute("error.type", type(exc).__name__)
            span.set_attribute("error.message", preview(redact(str(exc)), limit=120))
            raise
        finally:
            span.set_attribute("duration_ms", round((time.perf_counter() - started) * 1000, 3))


def _set_attrs(span: Span, attributes: Mapping[str, Any]) -> None:
    for key, value in attributes.items():
        if value is None:
            continue
        if key in {"query", "content", "assembled_text", "password", "database_url"}:
            continue
        if isinstance(value, (str, bool, int, float)):
            span.set_attribute(key, value)
        elif isinstance(value, (list, tuple)) and all(
            isinstance(x, (str, int)) for x in value[:20]
        ):
            span.set_attribute(key, ",".join(str(x) for x in value[:20]))


def query_attrs(query: str) -> dict[str, str]:
    return {
        "rag.query_fingerprint": fingerprint_text(query),
        "rag.query_preview": preview(query),
    }
