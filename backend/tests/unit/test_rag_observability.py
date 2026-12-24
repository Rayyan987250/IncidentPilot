from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from app.observability.phoenix import configure_phoenix, reset_phoenix_registration_for_tests
from app.observability.redact import fingerprint_text, preview, redact
from app.observability.tracing import (
    instrument_llama_index,
    rag_span,
    reset_instrumentation_for_tests,
)
from app.rag.context.assemble import assemble_knowledge_context
from app.rag.errors import RetrievalError
from app.rag.persistence.models import EMBEDDING_DIMENSION
from app.rag.retrieval.service import retrieve
from app.schemas.rag import RetrievalResult, RetrievedChunk
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


@pytest.fixture
def span_exporter(monkeypatch: pytest.MonkeyPatch) -> InMemorySpanExporter:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(
        "app.observability.tracing.get_tracer",
        lambda: provider.get_tracer("incidentpilot.rag"),
    )
    yield exporter


def test_redacts_secrets_and_previews() -> None:
    raw = (
        "password=supersecret Bearer abcdef "
        "postgresql://user:change_me@localhost:5432/db sk-abcdefghijk"
    )
    cleaned = redact(raw)
    assert "supersecret" not in cleaned
    assert "change_me" not in cleaned
    assert "abcdef" not in cleaned or "[REDACTED]" in cleaned
    assert ".env" not in preview("cat .env with secrets")
    assert fingerprint_text("q") != "q"


def test_span_attributes_omit_query_and_content(span_exporter: InMemorySpanExporter) -> None:
    with rag_span("rag.retrieve", {"query": "secret incident", "rag.query_fingerprint": "abc"}):
        pass
    spans = span_exporter.get_finished_spans()
    assert spans
    keys = set(spans[0].attributes or {})
    assert "query" not in keys
    assert "content" not in keys
    assert spans[0].attributes["rag.query_fingerprint"] == "abc"


def test_failed_operation_still_traced(span_exporter: InMemorySpanExporter) -> None:
    with pytest.raises(RuntimeError):
        with rag_span("rag.dense_search"):
            raise RuntimeError("hnsw down")
    spans = span_exporter.get_finished_spans()
    assert spans[0].name == "rag.dense_search"
    assert spans[0].status.status_code.name == "ERROR"
    assert spans[0].attributes["error.type"] == "RuntimeError"


def test_retrieve_span_hierarchy(
    span_exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    version = SimpleNamespace(
        id=uuid4(),
        version_number=1,
        embedding_dimension=EMBEDDING_DIMENSION,
    )
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: version)
    chunk = SimpleNamespace(
        id=uuid4(),
        document=SimpleNamespace(
            document_id="RUN-PAY-002",
            title="t",
            document_type="runbook",
            source_path="data/documents/runbooks/payment/x.md",
        ),
        content="timeout",
        section_title="S",
        heading_path=["S"],
        chunk_index=0,
        source_start_line=1,
        source_end_line=2,
    )
    retrieve(
        "payment timeout password=hidden",
        session_factory=MagicMock(return_value=MagicMock()),
        embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
        dense_search_fn=lambda *_a, **_k: [chunk],
        keyword_search_fn=lambda *_a, **_k: [],
    )
    names = [s.name for s in span_exporter.get_finished_spans()]
    assert "rag.retrieve" in names
    assert "rag.embed_query" in names
    assert "rag.dense_search" in names
    assert "rag.keyword_search" in names
    assert "rag.rrf_fusion" in names
    parent = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.retrieve")
    child = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.rrf_fusion")
    assert child.parent is not None
    assert child.parent.span_id == parent.context.span_id
    blob = str(parent.attributes)
    assert "hidden" not in blob
    assert "password=hidden" not in blob


def test_no_active_index_is_traced(
    span_exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.rag.retrieval.service.get_active_version", lambda _s: None)
    with pytest.raises(RetrievalError) as exc:
        retrieve(
            "checkout",
            session_factory=MagicMock(return_value=MagicMock()),
            embed_query_fn=lambda _q: [0.1] * EMBEDDING_DIMENSION,
        )
    assert exc.value.code == "no_active_index"
    names = [s.name for s in span_exporter.get_finished_spans()]
    assert "rag.retrieve" in names
    retrieve_span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.retrieve")
    assert retrieve_span.status.status_code.name == "ERROR"
    assert retrieve_span.attributes["error.code"] == "no_active_index"


def test_context_assembly_spans(span_exporter: InMemorySpanExporter) -> None:
    chunk = RetrievedChunk(
        chunk_id=str(uuid4()),
        document_id="RUN-A",
        title="T",
        document_type="runbook",
        source_path="data/documents/runbooks/a.md",
        content="timeout pool",
        section_title="S",
        heading_path=("S",),
        chunk_index=0,
        source_start_line=1,
        source_end_line=2,
        rank=1,
        fusion_score=0.02,
        index_version_id="11111111-1111-1111-1111-111111111111",
        index_version_number=1,
    )
    result = RetrievalResult(
        query="timeout",
        index_version_id=chunk.index_version_id,
        index_version_number=1,
        chunks=(chunk,),
        dense_candidate_count=1,
        keyword_candidate_count=0,
        fused_candidate_count=1,
        status="ok",
    )
    assemble_knowledge_context(result)
    names = {s.name for s in span_exporter.get_finished_spans()}
    assert "rag.context_assembly" in names
    assert "rag.rerank" in names
    assert "rag.relevance_filter" in names
    assert "rag.citation_validation" in names


def test_instrument_llama_index_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_instrumentation_for_tests()
    calls = {"n": 0}

    class Fake:
        def instrument(self, **_k):  # noqa: ANN003
            calls["n"] += 1

    monkeypatch.setattr(
        "openinference.instrumentation.llama_index.LlamaIndexInstrumentor",
        lambda: Fake(),
    )
    monkeypatch.setattr(
        "openinference.instrumentation.TraceConfig",
        lambda **_k: object(),
    )
    assert instrument_llama_index() is True
    assert instrument_llama_index() is False
    assert calls["n"] == 1


def test_configure_phoenix_does_not_auto_instrument(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_phoenix_registration_for_tests()
    captured: dict[str, object] = {}

    def register(**kwargs: object) -> None:
        captured.update(kwargs)

    import phoenix.otel as otel

    monkeypatch.setattr(otel, "register", register)
    monkeypatch.setattr("app.observability.phoenix.instrument_llama_index", lambda **_k: True)
    from app.core.config import Settings

    configure_phoenix(Settings(phoenix_enabled=True, phoenix_endpoint="http://localhost:6006"))
    assert captured.get("auto_instrument") is False
    assert captured.get("endpoint") == "http://localhost:6006/v1/traces"
