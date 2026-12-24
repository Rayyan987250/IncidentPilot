"""Qwen3 investigation planner. Application code validates and executes tools."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.investigation.llm import complete_json
from app.investigation.planner import MAX_TOOLS_PER_ROUND, HeuristicPlanner
from app.investigation.rca import build_evidence_report
from app.investigation.routing import select_tools
from app.prompts.investigation import SYSTEM_INSTRUCTIONS
from app.schemas.investigation import (
    DiagnosticPlan,
    Hypothesis,
    IncidentReport,
    IncidentRequest,
    InvestigationContext,
    ToolCall,
)
from app.schemas.rag import KnowledgeContext
from app.tools.registry import TOOLS


class ProposedCheck(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    reason: str = ""
    expected_information_gain: str = ""


class PlannerHypothesis(BaseModel):
    model_config = ConfigDict(extra="ignore")

    statement: str
    status: str = "proposed"
    supporting_evidence_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    notes: str | None = None


_TOOL_ALIASES = {
    "pg_stat_activity": "query_pg_stat_activity",
    "query_pg_stat": "query_pg_stat_activity",
    "payment_db_pool": "query_payment_db_pool",
    "payorbis": "query_payorbis_metrics",
    "provider_charges": "query_provider_charges",
    "rabbitmq": "query_rabbitmq_queues",
    "health_probes": "query_health_probes",
    "http_metrics": "query_http_metrics",
}


def _coerce_plan_payload(payload: dict) -> dict:
    checks = payload.get("proposed_checks") or []
    coerced: list[dict] = []
    if isinstance(checks, list):
        for item in checks:
            if isinstance(item, str):
                name = _TOOL_ALIASES.get(item, item)
                coerced.append({"tool_name": name, "arguments": {}, "reason": item})
            elif isinstance(item, dict):
                name = str(item.get("tool_name") or item.get("name") or "")
                item = dict(item)
                item["tool_name"] = _TOOL_ALIASES.get(name, name)
                coerced.append(item)
    payload = dict(payload)
    payload["proposed_checks"] = coerced
    return payload


class QwenPlanPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    investigation_objective: str = ""
    hypotheses: tuple[PlannerHypothesis, ...] = ()
    missing_information: tuple[str, ...] = ()
    proposed_checks: tuple[ProposedCheck, ...] = ()
    stop: bool = False
    report: IncidentReport | None = None


def _knowledge_block(knowledge: KnowledgeContext) -> list[dict[str, Any]]:
    passages: list[dict[str, Any]] = []
    for item in knowledge.passages:
        citation = item.citation
        passages.append(
            {
                "citation_id": item.citation_id,
                "document_title": citation.title,
                "document_type": citation.document_type,
                "service": None,
                "section_title": citation.section_title,
                "source_path": citation.source_path,
                "content": item.content[:280],
                "fusion_score": item.fusion_score,
                "relevance": item.relevance,
            }
        )
    return passages


def _compact_value(value: Any) -> Any:
    if isinstance(value, str):
        return value[:160]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(key): _compact_value(item) for key, item in list(value.items())[:8]}
    if isinstance(value, (list, tuple)):
        return [_compact_value(item) for item in list(value)[:6]]
    return str(value)[:160]


def _evidence_block(ledger: EvidenceLedger) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for record in ledger.records():
        preview = {
            key: _compact_value(record.observation[key])
            for key in list(record.observation)[:8]
            if key not in {"backends", "series", "preview", "charges", "queues"}
        }
        rows.append(
            {
                "evidence_id": record.evidence_id,
                "tool_name": record.tool_name,
                "original_evidence_ids": list(record.original_evidence_ids),
                "observation_kind": record.observation_kind,
                "execution_status": record.execution_status,
                "limitations": list(record.limitations),
                "observation_preview": preview,
            }
        )
    return rows


def _looks_like_echoed_prompt(payload: dict[str, Any]) -> bool:
    return any(key in payload for key in ("knowledge_passages", "available_tools", "incident"))


def _tool_catalog() -> list[dict[str, str]]:
    return [
        {"name": spec.name, "family": spec.family, "description": spec.description}
        for spec in TOOLS.values()
    ]


class QwenPlanner:
    """Live planner. Falls back to a labeled heuristic only when Qwen3 fails."""

    planner_id = "qwen3"

    def __init__(self, *, complete=complete_json, fallback: HeuristicPlanner | None = None) -> None:
        self._complete = complete
        self._fallback = fallback or HeuristicPlanner()
        self.last_mode = "qwen3"
        self.last_error: str | None = None

    def plan(
        self,
        *,
        request: IncidentRequest,
        context: InvestigationContext,
        knowledge: KnowledgeContext,
        ledger: EvidenceLedger,
        board: HypothesisBoard,
        round_index: int,
    ) -> DiagnosticPlan:
        try:
            prompt = self._prompt(
                request=request,
                context=context,
                knowledge=knowledge,
                ledger=ledger,
                board=board,
                round_index=round_index,
            )
            last_exc: Exception | None = None
            parsed = None
            for _attempt in range(3):
                try:
                    payload = self._complete(
                        system=SYSTEM_INSTRUCTIONS
                        + "\nReturn JSON only matching response_schema. "
                        + "Do not echo the input JSON, incident, knowledge_passages, "
                        + "evidence, or available_tools. "
                        + "Do not execute tools. Knowledge is not incident proof. "
                        + "tool_name must be one of the available_tools names.",
                        user=prompt,
                    )
                    if _looks_like_echoed_prompt(payload):
                        raise ValueError("planner echoed the input prompt")
                    coerced = _coerce_plan_payload(payload)
                    if isinstance(coerced.get("report"), dict):
                        try:
                            IncidentReport.model_validate(coerced["report"])
                        except Exception:
                            coerced["report"] = None
                    parsed = QwenPlanPayload.model_validate(coerced)
                    break
                except Exception as exc:
                    last_exc = exc
            if parsed is None:
                raise last_exc or RuntimeError("planner produced no payload")
            self.last_mode = "qwen3"
            self.last_error = None
            return self._to_plan(parsed, request, context, knowledge, ledger, round_index)
        except Exception as exc:
            self.last_mode = "heuristic_fallback"
            self.last_error = getattr(exc, "code", type(exc).__name__)
            plan = self._fallback.plan(
                request=request,
                context=context,
                knowledge=knowledge,
                ledger=ledger,
                board=board,
                round_index=round_index,
            )
            return plan

    def _prompt(
        self,
        *,
        request: IncidentRequest,
        context: InvestigationContext,
        knowledge: KnowledgeContext,
        ledger: EvidenceLedger,
        board: HypothesisBoard,
        round_index: int,
    ) -> str:
        lines = [
            f"ROUND {round_index}",
            "INCIDENT",
            f"id: {request.incident_id}",
            f"service: {request.affected_service}",
            f"environment: {request.environment}",
            f"severity: {request.severity}",
            "window_start: "
            + (
                context.time_window_start.isoformat()
                if context.time_window_start
                else "None"
            ),
            "window_end: "
            + (context.time_window_end.isoformat() if context.time_window_end else "None"),
            f"description: {request.description}",
            f"additional_context: {request.additional_context or ''}",
            f"KNOWLEDGE_STATUS {knowledge.status}",
            "KNOWLEDGE_PASSAGES (not incident proof)",
        ]
        for item in _knowledge_block(knowledge)[:6]:
            lines.append(
                f"[{item['citation_id']}] {item['document_title']} "
                f"({item['document_type']}): {item['content']}"
            )
        if knowledge.conflicts_preserved:
            lines.append("KNOWLEDGE_CONFLICTS_PRESERVED true")
        lines.append("EVIDENCE")
        evidence_rows = _evidence_block(ledger)
        if not evidence_rows:
            lines.append("none yet")
        for row in evidence_rows:
            lines.append(
                f"{row['evidence_id']} {row['tool_name']} {row['execution_status']} "
                f"original={','.join(row['original_evidence_ids']) or 'none'} "
                f"preview={json.dumps(row['observation_preview'], default=str)}"
            )
        lines.append("HYPOTHESES")
        if not board.items():
            lines.append("none yet")
        for item in board.items():
            lines.append(f"{item.hypothesis_id} {item.status}: {item.statement}")
        lines.append("AVAILABLE_TOOLS")
        for spec in _tool_catalog():
            lines.append(f"{spec['name']}: {spec['description']}")
        lines.extend(
            [
                "RULES",
                "Knowledge describes expected behavior; it does not prove a live incident.",
                "Support hypotheses only with EVD-TOOL evidence.",
                "Propose at most 4 allowlisted tools.",
                "If evidence is missing or conflicting, use inconclusive or insufficient_data.",
                "Never invent evidence IDs.",
                "OUTPUT_ONLY this JSON object and nothing else:",
                (
                    '{"investigation_objective":"string","hypotheses":[{"statement":"string",'
                    '"status":"proposed|supported|weakened|contradicted|unresolved"}],'
                    '"proposed_checks":[{"tool_name":"allowlisted tool name","arguments":{},'
                    '"reason":"string"}],"stop":false,"report":null}'
                ),
            ]
        )
        return "\n".join(lines)

    def _to_plan(
        self,
        parsed: QwenPlanPayload,
        request: IncidentRequest,
        context: InvestigationContext,
        knowledge: KnowledgeContext,
        ledger: EvidenceLedger,
        round_index: int,
    ) -> DiagnosticPlan:
        hypotheses = tuple(
            Hypothesis(
                hypothesis_id=f"HYP-{index + 1:03d}",
                statement=item.statement,
                status=item.status
                if item.status
                in {"proposed", "supported", "weakened", "contradicted", "unresolved"}
                else "unresolved",
                supporting_evidence_ids=tuple(
                    evd for evd in item.supporting_evidence_ids if evd.startswith("EVD-TOOL-")
                ),
                contradicting_evidence_ids=tuple(
                    evd for evd in item.contradicting_evidence_ids if evd.startswith("EVD-TOOL-")
                ),
                notes=item.notes,
            )
            for index, item in enumerate(parsed.hypotheses)
            if item.statement.strip()
        )
        if parsed.stop or (round_index >= 2 and ledger.records()):
            report = parsed.report or build_evidence_report(
                request_description=request.description,
                context=context,
                ledger=ledger,
                knowledge=knowledge,
            )
            return DiagnosticPlan(tool_calls=(), hypotheses=hypotheses, stop=True, report=report)

        calls: list[ToolCall] = []
        allowed_keys = {
            "incident_id",
            "service",
            "environment",
            "replica",
            "time_window_start",
            "time_window_end",
            "needle",
            "queue",
        }
        for check in parsed.proposed_checks[:MAX_TOOLS_PER_ROUND]:
            if check.tool_name not in TOOLS:
                continue
            arguments = {
                key: value
                for key, value in dict(check.arguments).items()
                if key in allowed_keys
            }
            arguments["incident_id"] = request.incident_id
            if request.affected_service and "service" not in arguments:
                arguments["service"] = request.affected_service
            if request.environment and "environment" not in arguments:
                arguments["environment"] = request.environment
            if context.time_window_start is not None:
                arguments["time_window_start"] = context.time_window_start.isoformat()
            if context.time_window_end is not None:
                arguments["time_window_end"] = context.time_window_end.isoformat()
            calls.append(ToolCall(name=check.tool_name, arguments=arguments))
        already = frozenset(record.tool_name for record in ledger.records())
        routed = select_tools(request, already_called=already)
        merged: list[ToolCall] = []
        seen: set[str] = set()
        for call in (*routed.selected, *calls):
            if call.name in seen or call.name in already:
                continue
            merged.append(call)
            seen.add(call.name)
            if len(merged) >= MAX_TOOLS_PER_ROUND:
                break
        calls = merged
        if not calls and ledger.records():
            report = build_evidence_report(
                request_description=request.description,
                context=context,
                ledger=ledger,
                knowledge=knowledge,
            )
            return DiagnosticPlan(hypotheses=hypotheses, stop=True, report=report)
        return DiagnosticPlan(tool_calls=tuple(calls), hypotheses=hypotheses, stop=False)


def default_live_planner() -> QwenPlanner:
    _ = get_settings()
    return QwenPlanner()
