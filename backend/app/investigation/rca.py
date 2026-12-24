"""Evidence-based root-cause assessment. Knowledge is never treated as proof."""

from __future__ import annotations

from typing import Any

from app.investigation.evidence import EvidenceLedger
from app.schemas.investigation import IncidentReport, InvestigationContext, InvestigationOutcome
from app.schemas.rag import KnowledgeContext


def _obs(ledger: EvidenceLedger, tool_name: str) -> list[dict[str, Any]]:
    return [
        row.observation
        for row in ledger.records()
        if row.tool_name == tool_name and row.execution_status == "ok"
    ]


def _ids(ledger: EvidenceLedger, *tool_names: str) -> tuple[str, ...]:
    wanted = set(tool_names)
    return tuple(
        row.evidence_id
        for row in ledger.records()
        if row.tool_name in wanted and row.execution_status == "ok"
    )


def assess_from_evidence(
    *,
    context: InvestigationContext,
    ledger: EvidenceLedger,
    knowledge: KnowledgeContext,
) -> tuple[InvestigationOutcome, str, tuple[str, ...], tuple[str, ...]]:
    records = ledger.records()
    ok_ids = tuple(row.evidence_id for row in records if row.execution_status == "ok")
    unknown = any(row.execution_status == "unknown" for row in records)
    limitations: list[str] = []
    if knowledge.status == "retrieval_failed":
        limitations.append("knowledge_retrieval_failed")
    if unknown:
        limitations.append("partial_or_missing_telemetry")

    pool_obs = _obs(ledger, "query_payment_db_pool")
    pg_obs = _obs(ledger, "query_pg_stat_activity")
    health_obs = _obs(ledger, "query_health_probes")
    deploy_obs = _obs(ledger, "query_deployment_events")
    charge_obs = _obs(ledger, "query_provider_charges")
    rabbit_obs = _obs(ledger, "query_rabbitmq_queues")
    msg_obs = _obs(ledger, "query_msggrid_metrics")

    overflow_max = 0.0
    pending_max = 0.0
    timeout_delta = 0.0
    for item in pool_obs:
        overflow_max = max(overflow_max, float(item.get("overflow_max") or 0))
        pending_max = max(pending_max, float(item.get("pending_max") or 0))
        timeout_delta = max(timeout_delta, float(item.get("acquire_timeouts_delta") or 0))
        series = item.get("series") or item.get("samples") or []
        for sample in series:
            labels = sample.get("labels") or {}
            metric = sample.get("metric")
            value = sample.get("max", sample.get("value") or 0)
            if metric == "shopsphere_db_pool_connections" and labels.get("state") == "overflow":
                overflow_max = max(overflow_max, float(value or 0))
            if metric == "shopsphere_db_pool_connections" and labels.get("state") == "pending":
                pending_max = max(pending_max, float(value or 0))

    backend_count = 0
    idle_txn = 0
    etl = 0
    long_queries = 0
    wait_io = 0
    for item in pg_obs:
        backend_count = max(backend_count, int(item.get("backend_count") or 0))
        idle_txn = max(idle_txn, int(item.get("idle_in_transaction") or 0))
        apps = item.get("by_application_name") or {}
        if isinstance(apps, dict):
            etl = max(etl, int(apps.get("pay_etl") or 0))
        long_queries = max(long_queries, int(item.get("long_running_queries") or 0))
        waits = item.get("by_wait_event") or {}
        if isinstance(waits, dict):
            wait_io = max(wait_io, int(waits.get("DataFileRead") or 0))

    ready_500 = 0
    ready_200 = 0
    for item in health_obs:
        counts = item.get("probe_counts") or {}
        if isinstance(counts, dict):
            for key, value in counts.items():
                if str(key).endswith(":500") or str(key).endswith(":503"):
                    ready_500 += int(value)
                if str(key).endswith(":200"):
                    ready_200 += int(value)

    recycle_zero = False
    for item in deploy_obs:
        for event in item.get("preview") or []:
            config = event.get("config") if isinstance(event, dict) else None
            if isinstance(config, dict) and config.get("POOL_RECYCLE_JITTER_SECONDS") == 0:
                recycle_zero = True

    captured_charge = False
    for item in charge_obs:
        for charge in item.get("charges") or []:
            if isinstance(charge, dict) and charge.get("provider_status") == "captured":
                captured_charge = True

    queue_growth = False
    unacked = 0
    for item in rabbit_obs:
        temporal = item.get("temporal") or {}
        if temporal.get("growth"):
            queue_growth = True
        queues = item.get("queues") or {}
        send = queues.get("notifications.send") if isinstance(queues, dict) else None
        if isinstance(send, dict):
            unacked = max(unacked, int(send.get("messages_unacked") or 0))

    msg_401 = 0
    for item in msg_obs:
        for sample in item.get("series") or item.get("samples") or []:
            labels = sample.get("labels") or {}
            code = str(labels.get("code") or labels.get("status") or "")
            value = sample.get("max", sample.get("value") or 0)
            if code == "401":
                msg_401 = max(msg_401, int(float(value or 0)))

    if ready_500 and ready_200 and abs(ready_500 - ready_200) <= max(ready_500, ready_200) * 0.2:
        return (
            "inconclusive",
            "Health probes disagree across the window; telemetry is conflicting and does not "
            "support a single confirmed cause.",
            (),
            tuple(limitations),
        )

    if idle_txn >= 10 and overflow_max < 5:
        ids = _ids(ledger, "query_pg_stat_activity", "query_payment_db_pool")
        return (
            "likely",
            "PostgreSQL snapshot shows many idle-in-transaction sessions while application pool "
            "overflow is not the dominant signal. This is supported by diagnostic evidence, "
            "not by retrieved documentation.",
            ids,
            tuple(limitations),
        )

    if (etl >= 10 or backend_count >= 90) and overflow_max < 5:
        ids = _ids(ledger, "query_pg_stat_activity", "query_payment_db_pool")
        return (
            "likely",
            "PostgreSQL backend counts are high and include non-application sessions such as "
            "pay_etl. Application overflow alone does not explain this pattern.",
            ids,
            tuple(limitations),
        )

    if long_queries >= 5 and wait_io >= 1 and overflow_max < 10:
        ids = _ids(ledger, "query_pg_stat_activity")
        return (
            "likely",
            "The PostgreSQL snapshot contains long-running active queries and IO wait events. "
            "This is distinct from application pool overflow.",
            ids,
            tuple(limitations),
        )

    if recycle_zero and overflow_max >= 5:
        ids = _ids(ledger, "query_deployment_events", "query_payment_db_pool")
        return (
            "likely",
            "Deployment telemetry shows pool recycle jitter disabled, and pool gauges show "
            "overflow during the same incident window.",
            ids,
            tuple(limitations),
        )

    if overflow_max >= 8 or (overflow_max >= 5 and (pending_max > 0 or timeout_delta > 0)):
        ids = _ids(ledger, "query_payment_db_pool", "query_service_logs", "query_pg_stat_activity")
        server_note = ""
        if backend_count and backend_count < 80:
            server_note = (
                f" PostgreSQL backend_count={backend_count} does not by itself show server "
                "connection exhaustion."
            )
        return (
            "likely",
            "Application pool telemetry shows overflow and related wait/timeout signals."
            + server_note,
            ids,
            tuple(limitations),
        )

    if captured_charge:
        ids = _ids(ledger, "query_provider_charges", "query_payorbis_metrics")
        return (
            "likely",
            "Provider charge lookup shows a captured payment with an idempotency key. "
            "This addresses unknown payment outcome using telemetry, not documentation.",
            ids,
            tuple(limitations),
        )

    if queue_growth or unacked >= 20:
        ids = _ids(ledger, "query_rabbitmq_queues")
        return (
            "inconclusive",
            "RabbitMQ telemetry shows unacked messages or ready-queue growth. The available "
            "window does not isolate a single confirmed consumer failure.",
            (),
            tuple(limitations),
        )

    if msg_401 >= 100:
        ids = _ids(ledger, "query_msggrid_metrics", "query_deployment_events")
        return (
            "likely",
            "MsgGrid metrics show a large 401 count, which is consistent with rejected "
            "notification credentials rather than a payment-pool failure.",
            ids,
            tuple(limitations),
        )

    if unknown and not ok_ids:
        return (
            "insufficient_data",
            "Required telemetry was unavailable; missing files were not invented.",
            (),
            tuple(limitations),
        )
    if ok_ids:
        return (
            "inconclusive",
            "Telemetry was collected but is insufficient to confirm a single root cause.",
            (),
            tuple(limitations),
        )
    return (
        "insufficient_data",
        "No diagnostic evidence was recorded.",
        (),
        tuple(limitations),
    )


def build_evidence_report(
    *,
    request_description: str,
    context: InvestigationContext,
    ledger: EvidenceLedger,
    knowledge: KnowledgeContext,
) -> IncidentReport:
    outcome, rca, supporting, extra_limits = assess_from_evidence(
        context=context,
        ledger=ledger,
        knowledge=knowledge,
    )
    k_ids = tuple(item.citation_id for item in knowledge.citations[:3])
    limitations = list(context.missing_information)
    limitations.extend(extra_limits)
    if outcome in {"likely", "confirmed"} and not supporting:
        outcome = "inconclusive"
        rca = "Telemetry was collected but supporting evidence IDs were incomplete."
    return IncidentReport(
        executive_summary=request_description.strip()[:400],
        incident_scope=context.incident_id,
        observed_symptoms=context.known_symptoms,
        root_cause_assessment=rca,
        outcome=outcome,
        supporting_evidence_ids=supporting if outcome in {"likely", "confirmed"} else (),
        knowledge_citation_ids=k_ids,
        recommended_next_steps=(
            "Review supporting EVD-TOOL records in the lab console.",
            "Do not apply production changes from this report.",
        ),
        limitations=tuple(dict.fromkeys(limitations)),
    )
