import pytest
from app.investigation.planner import HeuristicPlanner, ScriptedPlanner
from app.rag.errors import RetrievalError
from app.schemas.investigation import (
    DiagnosticPlan,
    Hypothesis,
    IncidentReport,
    IncidentRequest,
    ToolCall,
)
from app.schemas.rag import ContextPassage, KnowledgeCitation, KnowledgeContext
from app.workflows.investigation import run_investigation


def _request(**kwargs: object) -> IncidentRequest:
    payload = {
        "incident_id": "IP-01-A",
        "description": "payment-service checkout timeouts and SQLAlchemy pool errors",
        "affected_service": "payment-service",
        "environment": "production",
        "severity": "sev-1",
    }
    payload.update(kwargs)
    return IncidentRequest(**payload)  # type: ignore[arg-type]


def _knowledge(status: str = "ready", citations: tuple[str, ...] = ("K1",)) -> KnowledgeContext:
    items = tuple(
        KnowledgeCitation(
            citation_id=cid,
            document_id="runbook-pool",
            title="Pool",
            document_type="runbook",
            source_path="data/documents/runbooks/pool.md",
            section_title="Overflow",
            chunk_id=f"chunk-{cid}",
            chunk_index=index,
            source_start_line=1,
            source_end_line=4,
            index_version_id="v1",
            index_version_number=1,
        )
        for index, cid in enumerate(citations)
    )
    passages = tuple(
        ContextPassage(
            citation_id=c.citation_id,
            content="Pool overflow runbook.",
            relevance="unscored",
            reranker_id="noop",
            reranker_score=None,
            original_rank=index,
            final_rank=index,
            fusion_score=1.0,
            citation=c,
        )
        for index, c in enumerate(items)
    )
    return KnowledgeContext(
        query="timeouts",
        status=status,
        index_version_id="v1",
        index_version_number=1,
        reranker_id="noop",
        passages=passages,
        citations=items,
        rejected=(),
        token_count=12,
        target_tokens=3000,
        max_tokens=4000,
        conflicts_preserved=False,
        assembled_text="[K1] pool overflow",
    )


def _report(**kwargs: object) -> IncidentReport:
    payload = {
        "executive_summary": "Checkout timeouts.",
        "incident_scope": "IP-01-A",
        "observed_symptoms": ("timeouts",),
        "root_cause_assessment": "Insufficient to confirm a single cause.",
        "outcome": "inconclusive",
        "supporting_evidence_ids": (),
        "knowledge_citation_ids": (),
        "recommended_next_steps": ("Review EVD-TOOL records in the lab.",),
        "limitations": (),
    }
    payload.update(kwargs)
    return IncidentReport(**payload)  # type: ignore[arg-type]


def _pool_call() -> ToolCall:
    return ToolCall(
        name="query_payment_db_pool",
        arguments={"incident_id": "IP-01-A", "service": "payment-service"},
    )


@pytest.mark.asyncio
async def test_rag_failure_falls_back_to_tools() -> None:
    def fail(_query: str) -> KnowledgeContext:
        raise RetrievalError("index unavailable", code="retrieval_failed")

    planner = ScriptedPlanner(
        (
            DiagnosticPlan(tool_calls=(_pool_call(),), stop=False),
            DiagnosticPlan(stop=True, report=_report(limitations=("knowledge_retrieval_failed",))),
        )
    )
    result = await run_investigation(_request(), planner=planner, retrieve_fn=fail)
    assert result.knowledge_status == "retrieval_failed"
    assert result.evidence
    assert "knowledge_retrieval_failed" in result.limitations
    assert result.report is not None


@pytest.mark.asyncio
async def test_partial_knowledge_context_is_used() -> None:
    knowledge = _knowledge(status="partial")

    def retrieve(_query: str) -> KnowledgeContext:
        return knowledge

    planner = ScriptedPlanner(
        (
            DiagnosticPlan(
                tool_calls=(_pool_call(),),
                stop=True,
                report=_report(
                    knowledge_citation_ids=("K1",),
                    limitations=("partial_knowledge_context",),
                ),
            ),
        )
    )
    result = await run_investigation(_request(), planner=planner, retrieve_fn=retrieve)
    assert result.knowledge_status == "partial"
    assert result.report is not None
    assert result.report.knowledge_citation_ids == ("K1",)
    assert "partial_knowledge_context" in result.limitations


@pytest.mark.asyncio
async def test_invalid_tool_plans_are_skipped() -> None:
    planner = ScriptedPlanner(
        (
            DiagnosticPlan(
                tool_calls=(
                    ToolCall(name="shell", arguments={"incident_id": "IP-01-A"}),
                    ToolCall(
                        name="query_payment_db_pool",
                        arguments={"incident_id": "IP-01-A", "sql": "SELECT 1"},
                    ),
                    _pool_call(),
                ),
                stop=True,
                report=_report(),
            ),
        )
    )
    result = await run_investigation(
        _request(),
        planner=planner,
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert any(item.startswith("tool_not_allowed:shell") for item in result.limitations)
    assert any(item.startswith("invalid_arguments:") for item in result.limitations)
    assert any(row.tool_name == "query_payment_db_pool" for row in result.evidence)


@pytest.mark.asyncio
async def test_contradictory_evidence_stays_inconclusive() -> None:
    planner = ScriptedPlanner(
        (
            DiagnosticPlan(
                tool_calls=(
                    _pool_call(),
                    ToolCall(
                        name="query_health_probes",
                        arguments={"incident_id": "IP-01-A", "service": "payment-service"},
                    ),
                ),
                hypotheses=(
                    Hypothesis(
                        hypothesis_id="HYP-001",
                        statement="Pool overflow on pay-1.",
                        status="supported",
                        supporting_evidence_ids=(),
                    ),
                    Hypothesis(
                        hypothesis_id="HYP-002",
                        statement="All replicas are healthy and idle.",
                        status="contradicted",
                        contradicting_evidence_ids=(),
                    ),
                ),
                stop=True,
                report=_report(
                    outcome="inconclusive",
                    weakened_or_contradicted=("All replicas are healthy and idle.",),
                ),
            ),
        )
    )
    result = await run_investigation(
        _request(),
        planner=planner,
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert result.outcome == "inconclusive"
    statuses = {item.status for item in result.hypotheses}
    assert "contradicted" in statuses
    assert "supported" in statuses


@pytest.mark.asyncio
async def test_three_round_limit() -> None:
    calls = (
        _pool_call(),
        ToolCall(
            name="query_pg_stat_activity",
            arguments={"incident_id": "IP-01-A", "service": "payment-service"},
        ),
        ToolCall(
            name="query_health_probes",
            arguments={"incident_id": "IP-01-A", "service": "payment-service"},
        ),
        ToolCall(
            name="query_http_metrics",
            arguments={"incident_id": "IP-01-A", "service": "payment-service"},
        ),
    )
    planner = ScriptedPlanner(
        tuple(DiagnosticPlan(tool_calls=(call,), stop=False) for call in calls)
    )
    result = await run_investigation(
        _request(),
        planner=planner,
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert result.diagnostic_rounds == 3
    assert "three_round_limit" in result.limitations
    assert len({row.tool_name for row in result.evidence}) <= 3


@pytest.mark.asyncio
async def test_inconclusive_when_evidence_does_not_confirm() -> None:
    planner = ScriptedPlanner(
        (
            DiagnosticPlan(
                tool_calls=(_pool_call(),),
                stop=True,
                report=_report(outcome="inconclusive"),
            ),
        )
    )
    result = await run_investigation(
        _request(),
        planner=planner,
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert result.outcome == "inconclusive"
    assert result.report is not None
    assert result.report.outcome == "inconclusive"


@pytest.mark.asyncio
async def test_citation_validation_in_workflow() -> None:
    planner = ScriptedPlanner(
        (
            DiagnosticPlan(
                tool_calls=(),
                stop=True,
                report=_report(knowledge_citation_ids=("K99",), outcome="likely"),
            ),
        )
    )
    result = await run_investigation(
        _request(),
        planner=planner,
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert result.outcome == "insufficient_data"
    assert "citation_invalid" in result.limitations


@pytest.mark.asyncio
async def test_unsupported_rca_rejected() -> None:
    planner = ScriptedPlanner(
        (
            DiagnosticPlan(
                tool_calls=(),
                stop=True,
                report=_report(outcome="confirmed", supporting_evidence_ids=()),
            ),
        )
    )
    result = await run_investigation(
        _request(),
        planner=planner,
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert result.outcome == "insufficient_data"
    assert "unsupported_rca" in result.limitations
    assert result.report is not None
    assert result.report.outcome == "insufficient_data"


@pytest.mark.asyncio
async def test_heuristic_planner_uses_real_pool_telemetry() -> None:
    result = await run_investigation(
        _request(),
        planner=HeuristicPlanner(),
        retrieve_fn=lambda _q: _knowledge(),
    )
    assert result.diagnostic_rounds == 1
    assert result.evidence
    assert result.knowledge_status == "ready"
    assert result.outcome in {"likely", "inconclusive"}
    if result.outcome == "likely":
        assert result.report is not None
        assert result.report.supporting_evidence_ids
