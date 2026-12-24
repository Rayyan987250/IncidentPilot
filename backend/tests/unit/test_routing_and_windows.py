from datetime import UTC, datetime, timedelta, timezone

import pytest
from app.investigation.context import build_investigation_context
from app.investigation.errors import InvestigationError
from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.investigation.planner import HeuristicPlanner
from app.investigation.routing import select_tools
from app.investigation.timewindow import normalize_window
from app.schemas.investigation import IncidentRequest
from app.tools.execute import execute_named
from app.tools.parsers import in_window
from app.tools.store import resolve_telemetry_path
from app.workflows.investigation import empty_knowledge


def _request(description: str, **kwargs: object) -> IncidentRequest:
    payload = {
        "incident_id": "IP-01-A",
        "description": description,
        "affected_service": "payment-service",
        "environment": "production",
    }
    payload.update(kwargs)
    return IncidentRequest(**payload)  # type: ignore[arg-type]


def test_queuepool_selects_postgres_pool_tools_not_rabbitmq() -> None:
    decision = select_tools(
        _request("Checkout latency and QueuePool timeouts on payment-service.")
    )
    names = [call.name for call in decision.selected]
    assert "query_payment_db_pool" in names
    assert "query_pg_stat_activity" in names
    assert "query_rabbitmq_queues" not in names


def test_postgresql_connection_pool_routes_to_postgres() -> None:
    names = [
        call.name
        for call in select_tools(_request("PostgreSQL connection pool exhaustion")).selected
    ]
    assert "query_pg_stat_activity" in names or "query_payment_db_pool" in names
    assert "query_rabbitmq_queues" not in names


def test_rabbitmq_connection_pool_and_queue_select_rabbit() -> None:
    rabbit_pool = [
        call.name
        for call in select_tools(
            _request("RabbitMQ connection pool timeouts", incident_id="IP-03")
        ).selected
    ]
    rabbit_queue = [
        call.name
        for call in select_tools(
            _request("RabbitMQ queue unacked messages", incident_id="IP-03")
        ).selected
    ]
    assert "query_rabbitmq_queues" in rabbit_pool
    assert "query_rabbitmq_queues" in rabbit_queue


def test_application_pool_exhaustion_does_not_select_rabbit() -> None:
    names = [
        call.name
        for call in select_tools(_request("application pool exhaustion on pay-1")).selected
    ]
    assert "query_payment_db_pool" in names
    assert "query_rabbitmq_queues" not in names


def test_mixed_postgres_and_rabbit_terms_keep_both_families_bounded() -> None:
    decision = select_tools(
        _request("PostgreSQL connection pool and RabbitMQ unacked messages")
    )
    names = [call.name for call in decision.selected]
    assert len(names) <= 4
    assert "query_rabbitmq_queues" in names
    assert "query_payment_db_pool" in names or "query_pg_stat_activity" in names


def test_ip02_keeps_provider_charge_lookup() -> None:
    request = IncidentRequest(
        incident_id="IP-02",
        description="PayOrbis hang near 10s unknown outcome after provider timeout",
        affected_service="payment-service",
        environment="production",
    )
    names = [call.name for call in select_tools(request).selected]
    assert "query_provider_charges" in names
    assert "query_payorbis_metrics" in names
    assert len(names) <= 4


def test_idle_in_transaction_keeps_pg_stat_ahead_of_provider_tools() -> None:
    request = IncidentRequest(
        incident_id="IP-01-D",
        description=(
            "Webhook handler calls PayOrbis and leaves sessions in idle in transaction, "
            "holding pool slots."
        ),
        affected_service="payment-service",
        environment="production",
    )
    names = [call.name for call in select_tools(request).selected]
    assert "query_pg_stat_activity" in names


def test_ip05_selects_health_and_http_without_confirming() -> None:
    request = IncidentRequest(
        incident_id="IP-05",
        description=(
            "Checkout success rate drops. Multiple signals disagree. "
            "Telemetry gaps prevent isolating payment pool vs PayOrbis."
        ),
        affected_service="payment-service",
        environment="production",
    )
    names = [call.name for call in select_tools(request).selected]
    assert "query_health_probes" in names
    assert "query_http_metrics" in names


def test_heuristic_planner_passes_time_window() -> None:
    request = _request(
        "QueuePool timeouts",
        time_window_start=datetime(2026, 11, 4, 14, 0, tzinfo=UTC),
        time_window_end=datetime(2026, 11, 4, 15, 0, tzinfo=UTC),
    )
    plan = HeuristicPlanner().plan(
        request=request,
        context=build_investigation_context(request),
        knowledge=empty_knowledge("q", "unused"),
        ledger=EvidenceLedger(),
        board=HypothesisBoard(),
        round_index=0,
    )
    assert plan.tool_calls
    assert plan.tool_calls[0].arguments["time_window_start"].startswith("2026-11-04T14:00:00")


def test_utc_and_offset_windows_normalize() -> None:
    start, end, notes = normalize_window(
        datetime(2026, 11, 4, 14, 0, tzinfo=UTC),
        datetime(2026, 11, 4, 16, 0, tzinfo=timezone(timedelta(hours=2))),
    )
    assert start == datetime(2026, 11, 4, 14, 0, tzinfo=UTC)
    assert end == datetime(2026, 11, 4, 14, 0, tzinfo=UTC)
    assert notes == ()


def test_naive_windows_are_assumed_utc() -> None:
    start, end, notes = normalize_window(
        datetime(2026, 11, 4, 14, 0),
        datetime(2026, 11, 4, 15, 0),
    )
    assert start is not None and start.tzinfo is UTC
    assert end is not None and end.tzinfo is UTC
    assert "naive_timestamp_assumed_utc" in notes


def test_start_after_end_rejected() -> None:
    with pytest.raises(InvestigationError) as exc:
        normalize_window(
            datetime(2026, 11, 4, 16, 0, tzinfo=UTC),
            datetime(2026, 11, 4, 15, 0, tzinfo=UTC),
        )
    assert exc.value.code == "invalid_time_window"


def test_equal_window_is_allowed() -> None:
    stamp = datetime(2026, 11, 4, 14, 0, tzinfo=UTC)
    start, end, _notes = normalize_window(stamp, stamp)
    assert start == end == stamp


def test_dst_offset_converts_to_utc() -> None:
    eastern = timezone(timedelta(hours=-4))
    start, _end, notes = normalize_window(
        datetime(2026, 3, 8, 3, 30, tzinfo=eastern),
        datetime(2026, 3, 8, 5, 0, tzinfo=eastern),
    )
    assert start == datetime(2026, 3, 8, 7, 30, tzinfo=UTC)
    assert notes == ()


def test_naive_tool_window_does_not_crash() -> None:
    result = execute_named(
        "query_service_logs",
        {
            "incident_id": "IP-01-A",
            "service": "payment-service",
            "time_window_start": "2026-11-04T14:00:00",
            "time_window_end": "2026-11-04T15:00:00",
        },
    )
    assert result.status in {"ok", "unknown"}


def test_in_window_compares_naive_and_aware() -> None:
    ts = datetime(2026, 11, 4, 14, 30, tzinfo=UTC)
    assert in_window(ts, datetime(2026, 11, 4, 14, 0), datetime(2026, 11, 4, 15, 0))
    assert not in_window(ts, datetime(2026, 11, 4, 15, 0), datetime(2026, 11, 4, 16, 0))


def test_boundary_timestamps_are_inclusive() -> None:
    start = datetime(2026, 11, 4, 14, 0, tzinfo=UTC)
    end = datetime(2026, 11, 4, 15, 0, tzinfo=UTC)
    assert in_window(start, start, end)
    assert in_window(end, start, end)


def test_catalog_path_is_not_generic_telemetry() -> None:
    with pytest.raises(Exception) as exc:
        resolve_telemetry_path("data/scenarios/catalog/evidence-manifest.json")
    assert getattr(exc.value, "code", "") == "path_not_allowed"
