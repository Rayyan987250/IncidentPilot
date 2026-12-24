import pytest
from app.api.investigation_service import retrieve_for_api
from app.investigation.planner import ScriptedPlanner
from app.rag.errors import RetrievalError
from app.schemas.investigation import (
    DiagnosticPlan,
    IncidentReport,
    IncidentRequest,
    ToolCall,
)
from app.schemas.rag import ContextPassage, KnowledgeCitation, KnowledgeContext
from app.workflows.investigation import empty_knowledge, run_investigation


def _knowledge() -> KnowledgeContext:
    citation = KnowledgeCitation(
        citation_id="K1",
        document_id="runbook-pool",
        title="Pool",
        document_type="runbook",
        source_path="data/documents/runbooks/pool.md",
        section_title="Overflow",
        chunk_id="chunk-K1",
        chunk_index=0,
        source_start_line=1,
        source_end_line=4,
        index_version_id="v1",
        index_version_number=1,
    )
    passage = ContextPassage(
        citation_id="K1",
        content="Pool overflow runbook.",
        relevance="unscored",
        reranker_id="noop",
        reranker_score=None,
        original_rank=0,
        final_rank=0,
        fusion_score=1.0,
        citation=citation,
    )
    return KnowledgeContext(
        query="timeouts",
        status="ready",
        index_version_id="v1",
        index_version_number=1,
        reranker_id="noop",
        passages=(passage,),
        citations=(citation,),
        rejected=(),
        token_count=12,
        target_tokens=3000,
        max_tokens=4000,
        conflicts_preserved=False,
        assembled_text="[K1] pool overflow",
    )


@pytest.mark.asyncio
async def test_retrieve_for_api_preserves_failure_status(monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(_query: str):
        raise RetrievalError("no index", code="no_active_index")

    monkeypatch.setattr("app.api.investigation_service.retrieve_async", boom)
    knowledge = await retrieve_for_api("pool")
    assert knowledge.status == "retrieval_failed"
    assert knowledge.passages == ()


@pytest.mark.asyncio
async def test_investigation_result_includes_citation_metadata() -> None:
    request = IncidentRequest(
        incident_id="IP-01-A",
        description="pool timeouts",
        affected_service="payment-service",
        environment="production",
    )
    planner = ScriptedPlanner(
        (
            DiagnosticPlan(
                tool_calls=(
                    ToolCall(
                        name="query_payment_db_pool",
                        arguments={"incident_id": "IP-01-A", "service": "payment-service"},
                    ),
                ),
                stop=True,
                report=IncidentReport(
                    executive_summary="timeouts",
                    incident_scope="IP-01-A",
                    observed_symptoms=("timeouts",),
                    root_cause_assessment="Insufficient to confirm a single cause.",
                    outcome="inconclusive",
                    knowledge_citation_ids=("K1",),
                ),
            ),
        )
    )
    result = await run_investigation(
        request,
        planner=planner,
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert result.knowledge is not None
    assert result.knowledge.citations[0].title == "Pool"
    assert result.knowledge.citations[0].chunk_id == "chunk-K1"
    assert result.report is not None
    assert result.report.knowledge_citation_ids == ("K1",)


def test_empty_knowledge_is_not_ready() -> None:
    knowledge = empty_knowledge("q", "insufficient_context")
    assert knowledge.status == "insufficient_context"
    assert knowledge.citations == ()
