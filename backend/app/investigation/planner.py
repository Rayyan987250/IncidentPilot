"""Diagnostic planners. Tests inject a scripted planner; live uses Qwen3."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.investigation.rca import build_evidence_report
from app.investigation.routing import MAX_TOOLS_PER_ROUND, select_tools
from app.schemas.investigation import (
    DiagnosticPlan,
    Hypothesis,
    IncidentRequest,
    InvestigationContext,
    ToolCall,
)
from app.schemas.rag import KnowledgeContext
from app.tools.registry import TOOLS

MAX_DIAGNOSTIC_ROUNDS = 3


class InvestigationPlanner(Protocol):
    def plan(
        self,
        *,
        request: IncidentRequest,
        context: InvestigationContext,
        knowledge: KnowledgeContext,
        ledger: EvidenceLedger,
        board: HypothesisBoard,
        round_index: int,
    ) -> DiagnosticPlan: ...


RetrieveFn = Callable[[str], KnowledgeContext]


def tool_call_key(call: ToolCall) -> tuple[str, tuple[tuple[str, str], ...]]:
    items = tuple(sorted((str(k), repr(v)) for k, v in call.arguments.items()))
    return (call.name, items)


def filter_allowlisted_calls(
    calls: tuple[ToolCall, ...],
) -> tuple[tuple[ToolCall, ...], tuple[str, ...]]:
    accepted: list[ToolCall] = []
    rejected: list[str] = []
    omitted = calls[MAX_TOOLS_PER_ROUND:]
    for call in omitted:
        rejected.append(f"tool_cap:{call.name}")
    for call in calls[:MAX_TOOLS_PER_ROUND]:
        if call.name not in TOOLS:
            rejected.append(f"tool_not_allowed:{call.name}")
            continue
        if any(key in call.arguments for key in ("sql", "command", "shell", "path")):
            rejected.append(f"invalid_arguments:{call.name}")
            continue
        accepted.append(call)
    return tuple(accepted), tuple(rejected)


class ScriptedPlanner:
    """Deterministic planner for unit tests."""

    planner_id = "scripted"

    def __init__(self, rounds: tuple[DiagnosticPlan, ...]) -> None:
        self._rounds = rounds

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
        if round_index >= len(self._rounds):
            last = self._rounds[-1] if self._rounds else DiagnosticPlan(stop=True)
            return DiagnosticPlan(stop=True, report=last.report, hypotheses=last.hypotheses)
        return self._rounds[round_index]


class HeuristicPlanner:
    """Bounded fallback planner. Live investigations label this as fallback."""

    planner_id = "heuristic_fallback"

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
        if round_index >= 1:
            report = build_evidence_report(
                request_description=request.description,
                context=context,
                ledger=ledger,
                knowledge=knowledge,
            )
            return DiagnosticPlan(stop=True, report=report)
        routed = select_tools(request)
        return DiagnosticPlan(tool_calls=routed.selected, stop=False)

    def explain(self, request: IncidentRequest) -> tuple[str, ...]:
        return select_tools(request).reasons


def apply_hypotheses(board: HypothesisBoard, items: tuple[Hypothesis, ...]) -> None:
    existing = {item.hypothesis_id for item in board.items()}
    for item in items:
        if item.hypothesis_id in existing:
            board.replace(item)
        else:
            board.add(
                item.statement,
                status=item.status,
                supporting_evidence_ids=item.supporting_evidence_ids,
                contradicting_evidence_ids=item.contradicting_evidence_ids,
                notes=item.notes,
            )
