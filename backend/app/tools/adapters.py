"""Read-only diagnostic adapters. Missing files are unknown, never invented."""

from __future__ import annotations

from collections import Counter
from typing import Any

from app.investigation.evidence import EvidenceLedger
from app.investigation.timewindow import duration_seconds, parse_iso_utc
from app.observability.redact import preview, redact
from app.schemas.investigation import EvidenceRecord, ToolExecutionResult
from app.tools.args import ToolArgs
from app.tools.catalog import original_ids_for
from app.tools.parsers import (
    filter_prom_window,
    in_window,
    parse_iso,
    parse_prom,
    read_json,
    read_jsonl,
    summarize_prom_series,
)
from app.tools.store import telemetry_file

_QUERY_LIMIT = 180
_BACKEND_PREVIEW = 25


def _unknown(
    ledger: EvidenceLedger,
    *,
    tool_name: str,
    source_type: str,
    relative: str,
    args: ToolArgs,
    reason: str,
) -> ToolExecutionResult:
    record = ledger.add(
        tool_name=tool_name,
        source_type=source_type,
        source_path=relative,
        observation={"available": False},
        observation_kind="direct",
        execution_status="unknown",
        original_evidence_ids=original_ids_for(relative),
        service=args.service,
        environment=args.environment,
        time_window_start=args.time_window_start,
        time_window_end=args.time_window_end,
        limitations=(reason, "telemetry_not_invented"),
    )
    return ToolExecutionResult(tool_name=tool_name, status="unknown", evidence=(record,))


def _ok(
    ledger: EvidenceLedger,
    *,
    tool_name: str,
    source_type: str,
    relative: str,
    args: ToolArgs,
    observation: dict[str, Any],
    kind: str = "direct",
    limitations: tuple[str, ...] = (),
    extra: tuple[EvidenceRecord, ...] = (),
) -> ToolExecutionResult:
    limits = list(limitations)
    if args.time_window_start is None or args.time_window_end is None:
        limits.append("no_time_window_provided")
    record = ledger.add(
        tool_name=tool_name,
        source_type=source_type,
        source_path=relative,
        observation=observation,
        observation_kind=kind,  # type: ignore[arg-type]
        execution_status="ok",
        original_evidence_ids=original_ids_for(relative),
        service=args.service,
        environment=args.environment,
        time_window_start=args.time_window_start,
        time_window_end=args.time_window_end,
        limitations=tuple(dict.fromkeys(limits)),
    )
    return ToolExecutionResult(
        tool_name=tool_name,
        status="ok",
        evidence=(record, *extra),
    )


def _label_ok(labels: dict[str, str], args: ToolArgs) -> bool:
    if args.service and labels.get("service") not in {None, args.service}:
        return False
    if args.environment and labels.get("env") not in {None, args.environment}:
        return False
    if args.replica and labels.get("replica") not in {None, args.replica}:
        return False
    return True


def query_prom_file(
    ledger: EvidenceLedger,
    *,
    tool_name: str,
    args: ToolArgs,
    parts: tuple[str, ...],
    metric_prefix: str | None = None,
) -> ToolExecutionResult:
    relative, path = telemetry_file(args.incident_id, *parts)
    if path is None:
        return _unknown(
            ledger,
            tool_name=tool_name,
            source_type="prometheus",
            relative=relative,
            args=args,
            reason="file_missing",
        )
    rows = [
        row
        for row in filter_prom_window(
            parse_prom(path),
            args.time_window_start,
            args.time_window_end,
        )
        if _label_ok(row["labels"], args)
        and (metric_prefix is None or row["metric"].startswith(metric_prefix))
    ]
    summaries = summarize_prom_series(rows)
    latest = [
        {
            "metric": item["metric"],
            "labels": item["labels"],
            "value": item["last"],
            "ts_ms": item["last_ts_ms"],
        }
        for item in summaries
    ]
    return _ok(
        ledger,
        tool_name=tool_name,
        source_type="prometheus",
        relative=relative,
        args=args,
        observation={
            "samples": latest,
            "sample_count": len(latest),
            "series": summaries,
            "window_sample_count": len(rows),
        },
        limitations=("temporal_summary_preserves_first_last_min_max",),
    )


def query_payment_db_pool(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    result = query_prom_file(
        ledger,
        tool_name="query_payment_db_pool",
        args=args,
        parts=("metrics", args.incident_id, "payment-db-pool.prom"),
        metric_prefix="shopsphere_db_pool",
    )
    if result.status != "ok":
        return result
    series = result.evidence[0].observation.get("series") or []
    by_state: dict[str, float] = {}
    overflow_max = 0.0
    pending_max = 0.0
    timeout_delta = 0.0
    for sample in series:
        metric = sample.get("metric")
        labels = sample.get("labels") or {}
        if metric == "shopsphere_db_pool_connections":
            state = labels.get("state")
            if not state:
                continue
            by_state[state] = by_state.get(state, 0.0) + float(sample.get("last") or 0)
            if state == "overflow":
                overflow_max = max(overflow_max, float(sample.get("max") or 0))
            if state == "pending":
                pending_max = max(pending_max, float(sample.get("max") or 0))
        if metric == "shopsphere_db_pool_acquire_timeouts_total":
            timeout_delta += float(sample.get("delta") or 0)
    derived = ledger.add(
        tool_name="query_payment_db_pool",
        source_type="prometheus",
        source_path=result.evidence[0].source_path,
        observation={
            "checked_out_plus_overflow_sum": by_state,
            "overflow_max": overflow_max,
            "pending_max": pending_max,
            "acquire_timeouts_delta": timeout_delta,
        },
        observation_kind="derived",
        execution_status="ok",
        original_evidence_ids=result.evidence[0].original_evidence_ids,
        service=args.service,
        environment=args.environment,
        time_window_start=args.time_window_start,
        time_window_end=args.time_window_end,
        limitations=("sum_across_matching_replicas",),
    )
    return ToolExecutionResult(
        tool_name=result.tool_name,
        status="ok",
        evidence=(*result.evidence, derived),
    )


def _pg_snapshot(payload: Any) -> tuple[str | None, list[dict[str, Any]]]:
    if not isinstance(payload, dict):
        return None, []
    if isinstance(payload.get("rows"), list):
        rows = [row for row in payload["rows"] if isinstance(row, dict)]
        captured = payload.get("captured_at")
        return (str(captured) if captured else None), rows
    peak = payload.get("peak")
    if isinstance(peak, dict) and isinstance(peak.get("rows"), list):
        rows = [row for row in peak["rows"] if isinstance(row, dict)]
        captured = peak.get("captured_at")
        return (str(captured) if captured else None), rows
    return None, []


def _safe_query(value: object) -> str | None:
    if value is None:
        return None
    return preview(redact(str(value)), limit=_QUERY_LIMIT)


def _backend_preview(row: dict[str, Any], captured_at: str | None) -> dict[str, Any]:
    query_start = parse_iso_utc(str(row.get("query_start") or "") or None)
    xact_start = parse_iso_utc(str(row.get("xact_start") or "") or None)
    captured = parse_iso_utc(captured_at)
    item = {
        "pid": row.get("pid"),
        "datname": row.get("datname"),
        "usename": row.get("usename"),
        "application_name": row.get("application_name"),
        "state": row.get("state"),
        "wait_event_type": row.get("wait_event_type"),
        "wait_event": row.get("wait_event"),
        "query_start": row.get("query_start"),
        "xact_start": row.get("xact_start"),
        "state_change": row.get("state_change"),
        "backend_start": row.get("backend_start"),
        "query_duration_seconds": duration_seconds(query_start, captured),
        "xact_duration_seconds": duration_seconds(xact_start, captured),
        "query": _safe_query(row.get("query")),
    }
    if row.get("client_addr") is not None:
        item["client_addr"] = row.get("client_addr")
    return item


def query_pg_stat_activity(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    relative, path = telemetry_file(
        args.incident_id, "metrics", args.incident_id, "pg-stat-activity.json"
    )
    if path is None:
        return _unknown(
            ledger,
            tool_name="query_pg_stat_activity",
            source_type="pg_stat_activity",
            relative=relative,
            args=args,
            reason="file_missing",
        )
    payload = read_json(path)
    captured_at, rows = _pg_snapshot(payload)
    captured_ts = parse_iso(captured_at)
    if captured_ts is not None and not in_window(
        captured_ts, args.time_window_start, args.time_window_end
    ):
        return _ok(
            ledger,
            tool_name="query_pg_stat_activity",
            source_type="pg_stat_activity",
            relative=relative,
            args=args,
            observation={
                "captured_at": captured_at,
                "backend_count": 0,
                "by_state": {},
                "by_usename": {},
                "by_application_name": {},
                "idle_in_transaction": 0,
                "backends": [],
            },
            limitations=("snapshot_outside_time_window", "queries_are_not_executed"),
        )
    states = Counter(str(row.get("state") or "unknown") for row in rows)
    users = Counter(str(row.get("usename") or "unknown") for row in rows)
    apps = Counter(str(row.get("application_name") or "unknown") for row in rows)
    waits = Counter(
        str(row.get("wait_event") or "none")
        for row in rows
        if row.get("wait_event") or row.get("wait_event_type")
    )
    interesting = [
        row
        for row in rows
        if str(row.get("state") or "") in {"active", "idle in transaction"}
        or row.get("wait_event")
        or str(row.get("application_name") or "") not in {"", "pay-1", "pay-2", "pay-3"}
    ]
    preview_rows = interesting[:_BACKEND_PREVIEW] or rows[:_BACKEND_PREVIEW]
    backends = [_backend_preview(row, captured_at) for row in preview_rows]
    durations = [
        item["query_duration_seconds"]
        for item in (_backend_preview(row, captured_at) for row in rows)
        if item["query_duration_seconds"] is not None
    ]
    observation = {
        "captured_at": captured_at,
        "backend_count": len(rows),
        "by_state": dict(states),
        "by_usename": dict(users),
        "by_application_name": dict(apps),
        "by_wait_event": dict(waits),
        "idle_in_transaction": states.get("idle in transaction", 0),
        "long_running_queries": sum(1 for value in durations if value >= 5),
        "max_query_duration_seconds": max(durations) if durations else None,
        "backends": backends,
        "backend_preview_capped": len(rows) > len(backends),
    }
    return _ok(
        ledger,
        tool_name="query_pg_stat_activity",
        source_type="pg_stat_activity",
        relative=relative,
        args=args,
        observation=observation,
        limitations=("queries_are_not_executed", "query_text_truncated_and_redacted"),
    )


def query_payorbis_metrics(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    return query_prom_file(
        ledger,
        tool_name="query_payorbis_metrics",
        args=args,
        parts=("metrics", args.incident_id, "payorbis.prom"),
    )


def query_http_metrics(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    return query_prom_file(
        ledger,
        tool_name="query_http_metrics",
        args=args,
        parts=("metrics", args.incident_id, "http.prom"),
    )


def query_msggrid_metrics(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    return query_prom_file(
        ledger,
        tool_name="query_msggrid_metrics",
        args=args,
        parts=("metrics", args.incident_id, "msggrid.prom"),
    )


def query_logs(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    service = args.service or "payment-service"
    relative, path = telemetry_file(
        args.incident_id, "logs", args.incident_id, f"{service}.jsonl"
    )
    if path is None:
        return _unknown(
            ledger,
            tool_name="query_service_logs",
            source_type="logs",
            relative=relative,
            args=args,
            reason="file_missing",
        )
    rows = read_jsonl(path)
    matched: list[dict[str, Any]] = []
    for row in rows:
        ts = parse_iso(str(row.get("ts") or ""))
        if not in_window(ts, args.time_window_start, args.time_window_end):
            continue
        if args.replica and row.get("replica") != args.replica:
            continue
        if args.environment and row.get("env") != args.environment:
            continue
        if args.needle and args.needle.lower() not in str(row.get("msg") or "").lower():
            continue
        matched.append(
            {
                "ts": row.get("ts"),
                "level": row.get("level"),
                "replica": row.get("replica"),
                "msg": preview(redact(str(row.get("msg") or "")), limit=200),
                "http_status": row.get("http_status"),
                "outcome": row.get("outcome"),
            }
        )
    preview_rows = matched[:5]
    return _ok(
        ledger,
        tool_name="query_service_logs",
        source_type="logs",
        relative=relative,
        args=args,
        observation={"match_count": len(matched), "preview": preview_rows},
        limitations=("preview_capped_at_5",),
    )


def _queue_value(queues: dict[str, Any], queue: str, field: str) -> float | None:
    item = queues.get(queue)
    if not isinstance(item, dict) or field not in item:
        return None
    try:
        return float(item[field])
    except (TypeError, ValueError):
        return None


def query_rabbitmq_queues(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    relative, path = telemetry_file(args.incident_id, "metrics", args.incident_id, "rabbitmq.json")
    if path is None:
        return _unknown(
            ledger,
            tool_name="query_rabbitmq_queues",
            source_type="rabbitmq",
            relative=relative,
            args=args,
            reason="file_missing",
        )
    payload = read_json(path)
    samples = payload.get("samples") if isinstance(payload, dict) else None
    if not isinstance(samples, list) or not samples:
        return _unknown(
            ledger,
            tool_name="query_rabbitmq_queues",
            source_type="rabbitmq",
            relative=relative,
            args=args,
            reason="empty_snapshot",
        )
    windowed = [
        sample
        for sample in samples
        if isinstance(sample, dict)
        and in_window(
            parse_iso(str(sample.get("ts") or "")),
            args.time_window_start,
            args.time_window_end,
        )
    ]
    if not windowed:
        return _ok(
            ledger,
            tool_name="query_rabbitmq_queues",
            source_type="rabbitmq",
            relative=relative,
            args=args,
            observation={"sample_count": 0, "queues": {}, "temporal": {}},
            limitations=("no_samples_in_time_window",),
        )
    first = windowed[0]
    last = windowed[-1]
    queues = last.get("queues") if isinstance(last.get("queues"), dict) else {}
    if args.queue and isinstance(queues, dict):
        queues = {args.queue: queues.get(args.queue)}
    queue_name = args.queue or "notifications.send"
    ready_values = [
        value
        for sample in windowed
        if isinstance(sample.get("queues"), dict)
        for value in [_queue_value(sample["queues"], queue_name, "messages_ready")]
        if value is not None
    ]
    unacked_values = [
        value
        for sample in windowed
        if isinstance(sample.get("queues"), dict)
        for value in [_queue_value(sample["queues"], queue_name, "messages_unacked")]
        if value is not None
    ]
    temporal = {
        "queue": queue_name,
        "sample_count": len(windowed),
        "first_ts": first.get("ts"),
        "last_ts": last.get("ts"),
        "ready_first": ready_values[0] if ready_values else None,
        "ready_last": ready_values[-1] if ready_values else None,
        "ready_min": min(ready_values) if ready_values else None,
        "ready_max": max(ready_values) if ready_values else None,
        "ready_delta": (ready_values[-1] - ready_values[0]) if ready_values else None,
        "unacked_first": unacked_values[0] if unacked_values else None,
        "unacked_last": unacked_values[-1] if unacked_values else None,
        "unacked_max": max(unacked_values) if unacked_values else None,
        "growth": bool(ready_values and ready_values[-1] > ready_values[0]),
    }
    return _ok(
        ledger,
        tool_name="query_rabbitmq_queues",
        source_type="rabbitmq",
        relative=relative,
        args=args,
        observation={
            "ts": last.get("ts"),
            "queues": queues,
            "sample_count": len(windowed),
            "temporal": temporal,
        },
        limitations=("latest_sample_plus_window_trend",),
    )


def query_health_probes(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    relative, path = telemetry_file(args.incident_id, "health", args.incident_id, "probes.jsonl")
    if path is None:
        return _unknown(
            ledger,
            tool_name="query_health_probes",
            source_type="health",
            relative=relative,
            args=args,
            reason="file_missing",
        )
    rows = read_jsonl(path)
    counts: dict[str, int] = {}
    for row in rows:
        ts = parse_iso(str(row.get("ts") or ""))
        if not in_window(ts, args.time_window_start, args.time_window_end):
            continue
        if args.service and row.get("service") != args.service:
            continue
        key = f"{row.get('path')}:{row.get('status_code')}"
        counts[key] = counts.get(key, 0) + 1
    return _ok(
        ledger,
        tool_name="query_health_probes",
        source_type="health",
        relative=relative,
        args=args,
        observation={"probe_counts": counts, "row_count": sum(counts.values())},
    )


def query_deployment_events(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    relative, path = telemetry_file(
        args.incident_id, "deployments", args.incident_id, "events.jsonl"
    )
    if path is None:
        return _unknown(
            ledger,
            tool_name="query_deployment_events",
            source_type="deployments",
            relative=relative,
            args=args,
            reason="file_missing",
        )
    rows = [
        row
        for row in read_jsonl(path)
        if in_window(
            parse_iso(str(row.get("ts") or "")),
            args.time_window_start,
            args.time_window_end,
        )
    ]
    return _ok(
        ledger,
        tool_name="query_deployment_events",
        source_type="deployments",
        relative=relative,
        args=args,
        observation={"event_count": len(rows), "preview": rows[:10]},
        limitations=("preview_capped_at_10",),
    )


def query_provider_charges(args: ToolArgs, ledger: EvidenceLedger) -> ToolExecutionResult:
    relative, path = telemetry_file(args.incident_id, "metrics", args.incident_id, "provider.json")
    if path is None:
        return _unknown(
            ledger,
            tool_name="query_provider_charges",
            source_type="provider",
            relative=relative,
            args=args,
            reason="file_missing",
        )
    payload = read_json(path)
    charges = payload.get("charges") if isinstance(payload, dict) else []
    if not isinstance(charges, list):
        charges = []
    windowed = [
        row
        for row in charges
        if isinstance(row, dict)
        and in_window(
            parse_iso(str(row.get("ts") or "")),
            args.time_window_start,
            args.time_window_end,
        )
    ]
    return _ok(
        ledger,
        tool_name="query_provider_charges",
        source_type="provider",
        relative=relative,
        args=args,
        observation={"charge_count": len(windowed), "charges": windowed[:20]},
    )
