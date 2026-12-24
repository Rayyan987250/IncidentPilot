"""OpenTelemetry metrics. Low-cardinality labels only. No Prometheus sidecar."""

from __future__ import annotations

from opentelemetry import metrics

METER_NAME = "incidentpilot.rag"

_meter = metrics.get_meter(METER_NAME)

rag_requests_total = _meter.create_counter("incidentpilot_rag_requests_total")
rag_request_duration_ms = _meter.create_histogram("incidentpilot_rag_request_duration_seconds")
rag_embeddings_total = _meter.create_counter("incidentpilot_rag_embeddings_total")
rag_embedding_duration_ms = _meter.create_histogram("incidentpilot_rag_embedding_duration_seconds")
rag_candidates_total = _meter.create_counter("incidentpilot_rag_candidates_total")
rag_filtered_chunks_total = _meter.create_counter("incidentpilot_rag_filtered_chunks_total")
rag_context_tokens = _meter.create_histogram("incidentpilot_rag_context_tokens")
rag_citation_validation_total = _meter.create_counter("incidentpilot_rag_citation_validation_total")
rag_ingestion_runs_total = _meter.create_counter("incidentpilot_rag_ingestion_runs_total")


def record_request(*, operation: str, status: str, duration_s: float) -> None:
    attrs = {"operation": operation, "status": status}
    rag_requests_total.add(1, attrs)
    rag_request_duration_ms.record(duration_s, attrs)


def record_embedding(*, status: str, duration_s: float, batch_size: int) -> None:
    attrs = {"status": status}
    rag_embeddings_total.add(1, attrs)
    rag_embedding_duration_ms.record(duration_s, attrs)
    rag_candidates_total.add(batch_size, {"branch": "embed_batch"})


def record_candidates(*, branch: str, count: int) -> None:
    rag_candidates_total.add(count, {"branch": branch})


def record_filtered(*, reason: str, count: int) -> None:
    if count:
        rag_filtered_chunks_total.add(count, {"reason": reason})


def record_context_tokens(count: int) -> None:
    rag_context_tokens.record(count, {"stage": "assembled"})


def record_citation_validation(*, status: str) -> None:
    rag_citation_validation_total.add(1, {"status": status})


def record_ingestion(*, status: str) -> None:
    rag_ingestion_runs_total.add(1, {"status": status})
