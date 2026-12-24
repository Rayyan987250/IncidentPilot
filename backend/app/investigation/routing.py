"""Deterministic diagnostic routing from incident text and tool capabilities."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas.investigation import IncidentRequest, ToolCall
from app.tools.registry import TOOLS

MAX_TOOLS_PER_ROUND = 4

_WORD = re.compile(r"[a-z0-9_]+")


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _has_phrase(text: str, phrase: str) -> bool:
    return phrase in text.lower()


@dataclass(frozen=True)
class RankedTool:
    name: str
    score: int
    reason: str
    extra: dict[str, str] | None = None


@dataclass(frozen=True)
class RoutingDecision:
    selected: tuple[ToolCall, ...]
    omitted: tuple[str, ...]
    reasons: tuple[str, ...]


def _call(request: IncidentRequest, name: str, extra: dict[str, str] | None = None) -> ToolCall:
    arguments: dict[str, str] = {"incident_id": request.incident_id}
    if request.affected_service:
        arguments["service"] = request.affected_service
    if request.environment:
        arguments["environment"] = request.environment
    if request.time_window_start is not None:
        arguments["time_window_start"] = request.time_window_start.isoformat()
    if request.time_window_end is not None:
        arguments["time_window_end"] = request.time_window_end.isoformat()
    if extra:
        arguments.update(extra)
    return ToolCall(name=name, arguments=arguments)


def rank_tools(request: IncidentRequest) -> tuple[RankedTool, ...]:
    text = f"{request.description} {request.additional_context or ''}".lower()
    tokens = _tokens(text)
    service = request.affected_service
    ranked: list[RankedTool] = []

    pool = bool(
        tokens & {"queuepool", "sqlalchemy", "overflow"}
        or _has_phrase(text, "connection pool")
        or _has_phrase(text, "pool overflow")
        or _has_phrase(text, "pool timeout")
        or ("pool" in tokens and "rabbitmq" not in tokens and "rabbit" not in tokens)
    )
    postgres = bool(
        tokens
        & {
            "pg_stat_activity",
            "max_connections",
            "pay_etl",
            "backends",
            "backend",
            "sequential",
        }
        or _has_phrase(text, "idle in transaction")
        or _has_phrase(text, "idle-in-transaction")
        or _has_phrase(text, "state=active")
        or _has_phrase(text, "executing sql")
        or "postgres" in tokens
        or "postgresql" in tokens
    )
    rabbit = bool(
        tokens & {"rabbit", "rabbitmq", "unacked", "prefetch"}
        or (_has_phrase(text, "rabbitmq queue") or ("queue" in tokens and not pool))
    )
    provider = bool(
        tokens & {"payorbis", "psp", "idempotency"}
        or "provider" in tokens
        or "charge" in tokens
        or _has_phrase(text, "unknown outcome")
    )
    notify = bool(tokens & {"401", "403", "429", "credential", "msggrid", "email"})
    recycle = bool(tokens & {"recycle", "jitter"} or _has_phrase(text, "pool_recycle"))
    conflict = bool(
        tokens & {"conflicting", "incomplete", "disagree", "inconsistent"}
        or _has_phrase(text, "health probe")
        or "readiness" in tokens
    )
    checkout = "checkout" in tokens or "timeout" in tokens or "timeouts" in tokens

    if provider:
        ranked.append(
            RankedTool("query_provider_charges", 100, "provider charge and idempotency evidence")
        )
        ranked.append(RankedTool("query_payorbis_metrics", 95, "PayOrbis client metrics"))
    if pool:
        ranked.append(RankedTool("query_payment_db_pool", 90, "SQLAlchemy/application pool gauges"))
        ranked.append(
            RankedTool(
                "query_service_logs",
                80,
                "application pool timeout logs",
                {"needle": "QueuePool"},
            )
        )
        ranked.append(
            RankedTool("query_pg_stat_activity", 75, "distinguish pool vs server backends")
        )
    if postgres:
        ranked.append(RankedTool("query_pg_stat_activity", 98, "PostgreSQL backend snapshot"))
        ranked.append(RankedTool("query_payment_db_pool", 70, "application pool comparison"))
    if rabbit:
        ranked.append(RankedTool("query_rabbitmq_queues", 93, "RabbitMQ queue and unacked state"))
    if notify:
        ranked.append(RankedTool("query_msggrid_metrics", 94, "MsgGrid HTTP status metrics"))
        ranked.append(RankedTool("query_deployment_events", 88, "credential or deploy events"))
    if recycle:
        ranked.append(RankedTool("query_deployment_events", 91, "recycle or deploy configuration"))
        ranked.append(RankedTool("query_payment_db_pool", 72, "pool gauges around recycle"))
    if conflict or (checkout and not pool and not provider and not rabbit and not notify):
        health_score = 110 if conflict else 86
        http_score = 109 if conflict else 84
        ranked.append(
            RankedTool("query_health_probes", health_score, "health and readiness coverage")
        )
        ranked.append(RankedTool("query_http_metrics", http_score, "HTTP outcome coverage"))
        ranked.append(RankedTool("query_service_logs", 60, "service error logs"))
    if service == "notification-service" and not ranked:
        ranked.append(RankedTool("query_msggrid_metrics", 70, "notification service default"))
        ranked.append(RankedTool("query_rabbitmq_queues", 68, "notification queue default"))
    if service == "order-service" and not ranked:
        ranked.append(RankedTool("query_rabbitmq_queues", 70, "order service queue default"))
        ranked.append(RankedTool("query_http_metrics", 65, "order HTTP metrics"))
    if not ranked:
        ranked.append(RankedTool("query_health_probes", 50, "no specific family matched"))
        ranked.append(RankedTool("query_http_metrics", 49, "no specific family matched"))

    unique: dict[str, RankedTool] = {}
    for item in ranked:
        previous = unique.get(item.name)
        if previous is None or item.score > previous.score:
            unique[item.name] = item
    return tuple(sorted(unique.values(), key=lambda item: (-item.score, item.name)))


def select_tools(
    request: IncidentRequest,
    *,
    already_called: frozenset[str] | None = None,
    limit: int = MAX_TOOLS_PER_ROUND,
) -> RoutingDecision:
    skipped = already_called or frozenset()
    ranked = rank_tools(request)
    selected: list[ToolCall] = []
    omitted: list[str] = []
    reasons: list[str] = []
    for item in ranked:
        if item.name not in TOOLS:
            omitted.append(f"{item.name}:not_allowlisted")
            continue
        if item.name in skipped:
            omitted.append(f"{item.name}:already_called")
            continue
        if len(selected) >= limit:
            omitted.append(f"{item.name}:tool_cap")
            continue
        selected.append(_call(request, item.name, item.extra))
        reasons.append(f"{item.name}:{item.reason}")
    if not selected and not skipped:
        fallback = _call(request, "query_health_probes")
        selected.append(fallback)
        reasons.append("query_health_probes:fallback_coverage")
    return RoutingDecision(tuple(selected), tuple(omitted), tuple(reasons))
