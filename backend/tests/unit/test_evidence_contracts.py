from app.investigation.evidence import EvidenceLedger
from app.tools.catalog import original_ids_for
from app.tools.execute import execute_named


def test_pg_stat_preserves_backend_fields() -> None:
    result = execute_named("query_pg_stat_activity", {"incident_id": "IP-01-C"})
    assert result.status == "ok"
    obs = result.evidence[0].observation
    assert obs["backend_count"] >= 1
    assert obs["backends"]
    row = obs["backends"][0]
    for key in (
        "pid",
        "datname",
        "usename",
        "application_name",
        "state",
        "wait_event_type",
        "wait_event",
        "query_start",
        "state_change",
        "query_duration_seconds",
        "query",
    ):
        assert key in row
    assert "queries_are_not_executed" in result.evidence[0].limitations


def test_pg_stat_exposes_etl_application_name() -> None:
    result = execute_named("query_pg_stat_activity", {"incident_id": "IP-01-B"})
    apps = result.evidence[0].observation["by_application_name"]
    assert apps.get("pay_etl", 0) >= 1


def test_pg_stat_idle_in_transaction_survives() -> None:
    result = execute_named("query_pg_stat_activity", {"incident_id": "IP-01-D"})
    assert result.evidence[0].observation["idle_in_transaction"] >= 1


def test_original_catalog_ids_are_preserved() -> None:
    result = execute_named(
        "query_payment_db_pool",
        {"incident_id": "IP-01-A", "service": "payment-service"},
    )
    record = result.evidence[0]
    assert record.evidence_id.startswith("EVD-TOOL-")
    assert record.original_evidence_ids
    assert all(item.startswith("EVD-IP-") for item in record.original_evidence_ids)
    assert original_ids_for(record.source_path)


def test_pool_tool_keeps_temporal_series() -> None:
    result = execute_named(
        "query_payment_db_pool",
        {"incident_id": "IP-01-A", "service": "payment-service"},
    )
    series = result.evidence[0].observation["series"]
    assert series
    sample = series[0]
    for key in ("first", "last", "min", "max", "avg", "delta", "sample_count"):
        assert key in sample


def test_rabbitmq_preserves_latest_and_trend() -> None:
    result = execute_named("query_rabbitmq_queues", {"incident_id": "IP-03"})
    obs = result.evidence[0].observation
    assert obs["queues"]["notifications.send"]["messages_unacked"] == 60
    assert obs["temporal"]["sample_count"] >= 1
    assert "ready_first" in obs["temporal"]
    assert "ready_last" in obs["temporal"]


def test_ledger_rejects_non_evd_original_ids() -> None:
    ledger = EvidenceLedger()
    try:
        ledger.add(
            tool_name="query_payment_db_pool",
            source_type="prometheus",
            source_path="data/scenarios/metrics/IP-01-A/payment-db-pool.prom",
            observation={"ok": True},
            observation_kind="direct",
            execution_status="ok",
            original_evidence_ids=("NOT-AN-ID",),
        )
    except Exception as exc:
        assert getattr(exc, "code", "") == "evidence_id_invalid"
    else:
        raise AssertionError("expected invalid original evidence id")
