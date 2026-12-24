from datetime import UTC, datetime

import pytest
from app.investigation.context import build_investigation_context
from app.investigation.errors import InvestigationError, ToolError
from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.investigation.session import run_diagnostics
from app.schemas.investigation import IncidentRequest, ToolCall
from app.tools.execute import execute_named, execute_tool
from app.tools.registry import list_tools
from app.tools.store import resolve_telemetry_path


def test_tool_allowlist() -> None:
    names = {spec.name for spec in list_tools()}
    assert "query_payment_db_pool" in names
    assert "query_rabbitmq_queues" in names
    assert all(spec.read_only for spec in list_tools())
    with pytest.raises(ToolError) as exc:
        execute_named("shell", {"incident_id": "IP-01-A"})
    assert exc.value.code == "tool_not_allowed"


def test_invalid_arguments_rejected() -> None:
    with pytest.raises(ToolError) as exc:
        execute_named(
            "query_payment_db_pool",
            {"incident_id": "IP-01-A", "sql": "SELECT 1"},
        )
    assert exc.value.code == "invalid_arguments"
    with pytest.raises(ToolError):
        execute_named("query_service_logs", {"incident_id": "IP-01-A", "needle": "drop table x"})
    with pytest.raises(ToolError):
        execute_named("query_payment_db_pool", {"incident_id": "IP-99"})


def test_ground_truth_path_rejected() -> None:
    with pytest.raises(ToolError) as exc:
        resolve_telemetry_path("data/scenarios/ground_truth/IP-01-A.yaml")
    assert exc.value.code == "path_not_allowed"
    with pytest.raises(ToolError):
        resolve_telemetry_path("data/scenarios/metrics/../ground_truth/IP-01-A.yaml")


def test_missing_telemetry_is_unknown_not_invented() -> None:
    result = execute_named(
        "query_msggrid_metrics",
        {"incident_id": "IP-01-A"},
    )
    assert result.status == "unknown"
    assert result.evidence[0].observation == {"available": False}
    assert "telemetry_not_invented" in result.evidence[0].limitations


def test_payment_pool_direct_and_derived() -> None:
    ledger = EvidenceLedger()
    result = execute_tool(
        ToolCall(
            name="query_payment_db_pool",
            arguments={"incident_id": "IP-01-A", "service": "payment-service"},
        ),
        ledger,
    )
    assert result.status == "ok"
    kinds = {row.observation_kind for row in result.evidence}
    assert kinds == {"direct", "derived"}
    direct = next(row for row in result.evidence if row.observation_kind == "direct")
    assert direct.source_path.endswith("payment-db-pool.prom")
    assert direct.evidence_id.startswith("EVD-TOOL-")
    samples = direct.observation["samples"]
    pay1 = [
        s
        for s in samples
        if s["labels"].get("replica") == "pay-1" and s["metric"] == "shopsphere_db_pool_connections"
    ]
    by_state = {s["labels"]["state"]: s["value"] for s in pay1}
    assert by_state.get("checked_out") == 20
    assert by_state.get("overflow") == 10


def test_pg_stat_does_not_execute_queries() -> None:
    result = execute_named("query_pg_stat_activity", {"incident_id": "IP-01-A"})
    assert result.status == "ok"
    obs = result.evidence[0].observation
    assert obs["backend_count"] >= 1
    assert "queries_are_not_executed" in result.evidence[0].limitations
    assert "SELECT" not in str(obs.get("by_state"))


def test_logs_and_health_read_real_files() -> None:
    logs = execute_named(
        "query_service_logs",
        {
            "incident_id": "IP-01-A",
            "service": "payment-service",
            "needle": "QueuePool",
        },
    )
    assert logs.status == "ok"
    assert logs.evidence[0].observation["match_count"] >= 1
    health = execute_named(
        "query_health_probes",
        {"incident_id": "IP-01-A", "service": "payment-service"},
    )
    assert health.status == "ok"
    assert health.evidence[0].observation["row_count"] >= 1


def test_rabbitmq_latest_sample() -> None:
    result = execute_named("query_rabbitmq_queues", {"incident_id": "IP-03"})
    assert result.status == "ok"
    queues = result.evidence[0].observation["queues"]
    send = queues["notifications.send"]
    assert send["messages_unacked"] == 60
    assert send["prefetch"] == 20
    assert send["consumers"] == 3


def test_does_not_invent_time_window() -> None:
    request = IncidentRequest(
        incident_id="IP-01-A",
        description="Checkout timeouts on payment-service",
        affected_service="payment-service",
        environment="production",
    )
    context = build_investigation_context(request)
    assert context.invented_time_window is False
    assert "time_window" in context.missing_information
    assert "order-service" in context.cross_service_dependencies


def test_interpretation_cannot_be_direct_evidence() -> None:
    ledger = EvidenceLedger()
    with pytest.raises(InvestigationError) as exc:
        ledger.add(
            tool_name="query_payment_db_pool",
            source_type="prometheus",
            source_path="data/scenarios/metrics/IP-01-A/payment-db-pool.prom",
            observation={"cause": "pool exhaustion"},
            observation_kind="interpretation",
            execution_status="ok",
        )
    assert exc.value.code == "interpretation_not_evidence"


def test_hypothesis_is_not_telemetry() -> None:
    board = HypothesisBoard()
    hyp = board.add("Application pool exhaustion", status="proposed")
    assert hyp.hypothesis_id.startswith("HYP-")
    assert hyp.status == "proposed"
    ledger = EvidenceLedger()
    execute_named("query_http_metrics", {"incident_id": "IP-01-A"}, ledger)
    assert all(item.evidence_id.startswith("EVD-TOOL-") for item in ledger.records())
    assert hyp.hypothesis_id not in {item.evidence_id for item in ledger.records()}


def test_run_diagnostics_packet() -> None:
    request = IncidentRequest(
        incident_id="IP-02",
        description="PayOrbis hang near 10s unknown outcome",
        affected_service="payment-service",
        environment="production",
        time_window_start=datetime(2026, 6, 8, 17, 0, tzinfo=UTC),
        time_window_end=datetime(2026, 6, 8, 18, 0, tzinfo=UTC),
        severity="sev-2",
    )
    result = run_diagnostics(
        request,
        (
            ToolCall(name="query_payorbis_metrics", arguments={"incident_id": "IP-02"}),
            ToolCall(name="query_provider_charges", arguments={"incident_id": "IP-02"}),
        ),
    )
    assert result.knowledge_status == "unused"
    assert result.outcome in {"inconclusive", "insufficient_data"}
    assert result.evidence
    assert result.context.invented_time_window is False
    charges = next(e for e in result.evidence if e.tool_name == "query_provider_charges")
    assert charges.observation["charge_count"] >= 1
    assert charges.observation["charges"][0]["provider_status"] == "captured"
