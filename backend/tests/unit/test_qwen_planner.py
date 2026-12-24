import pytest
from app.investigation.context import build_investigation_context
from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.investigation.qwen import QwenPlanner
from app.schemas.investigation import IncidentRequest
from app.workflows.investigation import empty_knowledge, run_investigation


def _request() -> IncidentRequest:
    return IncidentRequest(
        incident_id="IP-01-A",
        description="payment-service checkout timeouts and SQLAlchemy pool errors",
        affected_service="payment-service",
        environment="production",
        severity="sev-1",
    )


def test_qwen_planner_receives_knowledge_and_returns_allowlisted_tools() -> None:
    captured: dict[str, str] = {}

    def complete(*, system: str, user: str, **_kwargs: object) -> dict:
        captured["user"] = user
        captured["system"] = system
        return {
            "investigation_objective": "Distinguish pool vs server pressure",
            "hypotheses": [
                {"statement": "Application pool overflow", "status": "proposed"}
            ],
            "proposed_checks": [
                {
                    "tool_name": "query_payment_db_pool",
                    "arguments": {},
                    "reason": "pool gauges",
                }
            ],
            "stop": False,
        }

    knowledge = empty_knowledge("pool", "ready")
    knowledge = knowledge.model_copy(
        update={
            "assembled_text": "[K1] pool overflow",
            "passages": (),
        }
    )
    planner = QwenPlanner(complete=complete)
    request = _request()
    plan = planner.plan(
        request=request,
        context=build_investigation_context(request),
        knowledge=knowledge,
        ledger=EvidenceLedger(),
        board=HypothesisBoard(),
        round_index=0,
    )
    assert "KNOWLEDGE_PASSAGES" in captured["user"]
    assert "OUTPUT_ONLY" in captured["user"]
    assert "not prove" in captured["system"] or "not incident proof" in captured["system"]
    assert "Do not echo the input JSON" in captured["system"]
    assert plan.tool_calls[0].name == "query_payment_db_pool"
    assert planner.last_mode == "qwen3"


def test_qwen_planner_retries_when_model_echoes_prompt() -> None:
    calls = {"n": 0}

    def complete(**_kwargs: object) -> dict:
        calls["n"] += 1
        if calls["n"] == 1:
            return {"incident": {"incident_id": "IP-01-A"}, "knowledge_passages": []}
        return {
            "proposed_checks": [{"tool_name": "query_payment_db_pool", "arguments": {}}],
            "stop": False,
        }

    planner = QwenPlanner(complete=complete)
    request = _request()
    plan = planner.plan(
        request=request,
        context=build_investigation_context(request),
        knowledge=empty_knowledge("pool", "unused"),
        ledger=EvidenceLedger(),
        board=HypothesisBoard(),
        round_index=0,
    )
    assert calls["n"] == 2
    assert planner.last_mode == "qwen3"
    assert plan.tool_calls[0].name == "query_payment_db_pool"


def test_qwen_planner_falls_back_when_model_fails() -> None:
    def complete(**_kwargs: object) -> dict:
        raise RuntimeError("offline")

    planner = QwenPlanner(complete=complete)
    request = _request()
    plan = planner.plan(
        request=request,
        context=build_investigation_context(request),
        knowledge=empty_knowledge("pool", "unused"),
        ledger=EvidenceLedger(),
        board=HypothesisBoard(),
        round_index=0,
    )
    assert planner.last_mode == "heuristic_fallback"
    assert plan.tool_calls


def test_qwen_coverage_keeps_ip05_health_and_http_tools() -> None:
    def complete(**_kwargs: object) -> dict:
        return {
            "proposed_checks": [
                {"tool_name": "query_payment_db_pool", "arguments": {}},
                {"tool_name": "query_payorbis_metrics", "arguments": {}},
            ],
            "stop": False,
        }

    planner = QwenPlanner(complete=complete)
    request = IncidentRequest(
        incident_id="IP-05",
        description=(
            "Checkout success rate drops. Multiple signals disagree. "
            "Telemetry gaps prevent isolating payment pool vs PayOrbis."
        ),
        affected_service="payment-service",
        environment="production",
    )
    plan = planner.plan(
        request=request,
        context=build_investigation_context(request),
        knowledge=empty_knowledge("conflict", "ready"),
        ledger=EvidenceLedger(),
        board=HypothesisBoard(),
        round_index=0,
    )
    names = [call.name for call in plan.tool_calls]
    assert "query_health_probes" in names
    assert "query_http_metrics" in names
    assert len(names) <= 4
    assert planner.last_mode == "qwen3"


def test_qwen_drops_unknown_tool_argument_keys() -> None:
    def complete(**_kwargs: object) -> dict:
        return {
            "proposed_checks": [
                {
                    "tool_name": "query_payment_db_pool",
                    "arguments": {"metric": "overflow", "reason": "pool"},
                }
            ],
            "stop": False,
        }

    planner = QwenPlanner(complete=complete)
    request = _request()
    plan = planner.plan(
        request=request,
        context=build_investigation_context(request),
        knowledge=empty_knowledge("pool", "unused"),
        ledger=EvidenceLedger(),
        board=HypothesisBoard(),
        round_index=0,
    )
    assert plan.tool_calls[0].arguments["incident_id"] == "IP-01-A"
    assert "metric" not in plan.tool_calls[0].arguments
    assert "reason" not in plan.tool_calls[0].arguments


def test_qwen_rejects_unknown_tools_by_omission() -> None:
    def complete(**_kwargs: object) -> dict:
        return {
            "proposed_checks": [{"tool_name": "shell", "arguments": {"command": "ls"}}],
            "stop": False,
        }

    planner = QwenPlanner(complete=complete)
    request = _request()
    plan = planner.plan(
        request=request,
        context=build_investigation_context(request),
        knowledge=empty_knowledge("pool", "unused"),
        ledger=EvidenceLedger(),
        board=HypothesisBoard(),
        round_index=0,
    )
    assert all(call.name != "shell" for call in plan.tool_calls)


@pytest.mark.asyncio
async def test_workflow_records_knowledge_payload() -> None:
    knowledge = empty_knowledge("timeouts", "ready")

    def retrieve(_query: str):
        return knowledge

    def complete(**_kwargs: object) -> dict:
        return {
            "proposed_checks": [
                {"tool_name": "query_payment_db_pool", "arguments": {}}
            ],
            "stop": False,
        }

    planner = QwenPlanner(complete=complete)
    result = await run_investigation(_request(), planner=planner, retrieve_fn=retrieve)
    assert result.knowledge is not None
    assert result.knowledge_status == "ready"
    assert result.planner_mode == "qwen3"
    assert result.evidence
