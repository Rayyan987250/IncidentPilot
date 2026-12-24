"""Allowlisted read-only diagnostic tools."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.investigation.errors import ToolError
from app.investigation.evidence import EvidenceLedger
from app.schemas.investigation import ToolExecutionResult
from app.tools.adapters import (
    query_deployment_events,
    query_health_probes,
    query_http_metrics,
    query_logs,
    query_msggrid_metrics,
    query_payment_db_pool,
    query_payorbis_metrics,
    query_pg_stat_activity,
    query_provider_charges,
    query_rabbitmq_queues,
)
from app.tools.args import ToolArgs

ToolHandler = Callable[[ToolArgs, EvidenceLedger], ToolExecutionResult]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    family: str
    description: str
    handler: ToolHandler
    read_only: bool = True


TOOLS: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (
        ToolSpec(
            "query_payment_db_pool",
            "payment",
            "Read payment-service SQLAlchemy pool gauges.",
            query_payment_db_pool,
        ),
        ToolSpec(
            "query_pg_stat_activity",
            "payment",
            "Summarize a pg_stat_activity snapshot. Does not execute queries.",
            query_pg_stat_activity,
        ),
        ToolSpec(
            "query_payorbis_metrics",
            "payment",
            "Read PayOrbis client metrics.",
            query_payorbis_metrics,
        ),
        ToolSpec(
            "query_provider_charges",
            "payment",
            "Read captured PayOrbis charge lookups when present.",
            query_provider_charges,
        ),
        ToolSpec(
            "query_http_metrics",
            "general",
            "Read HTTP code metrics for the scenario.",
            query_http_metrics,
        ),
        ToolSpec(
            "query_service_logs",
            "general",
            "Read service JSONL logs with optional needle.",
            query_logs,
        ),
        ToolSpec(
            "query_rabbitmq_queues",
            "order",
            "Read the latest RabbitMQ queue snapshot.",
            query_rabbitmq_queues,
        ),
        ToolSpec(
            "query_msggrid_metrics",
            "notification",
            "Read MsgGrid HTTP metrics.",
            query_msggrid_metrics,
        ),
        ToolSpec(
            "query_health_probes",
            "general",
            "Count liveness/readiness probe results.",
            query_health_probes,
        ),
        ToolSpec(
            "query_deployment_events",
            "general",
            "Read deployment/secret events for the scenario.",
            query_deployment_events,
        ),
    )
}


def get_tool(name: str) -> ToolSpec:
    spec = TOOLS.get(name)
    if spec is None:
        raise ToolError(f"tool is not allowlisted: {name}", code="tool_not_allowed")
    if not spec.read_only:
        raise ToolError("mutating tools are not permitted", code="tool_not_readonly")
    return spec


def list_tools(*, family: str | None = None) -> tuple[ToolSpec, ...]:
    specs = tuple(TOOLS.values())
    if family:
        specs = tuple(item for item in specs if item.family == family)
    return specs
