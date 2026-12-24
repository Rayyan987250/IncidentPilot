"""Assemble a Phase 9 investigation packet without LLM planning."""

from __future__ import annotations

from app.investigation.context import build_investigation_context
from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.schemas.investigation import IncidentRequest, InvestigationResult, ToolCall
from app.tools.execute import execute_tool


def run_diagnostics(
    request: IncidentRequest,
    calls: tuple[ToolCall, ...] = (),
) -> InvestigationResult:
    context = build_investigation_context(request)
    ledger = EvidenceLedger()
    board = HypothesisBoard()
    limitations = list(context.missing_information)
    for call in calls:
        result = execute_tool(call, ledger)
        if result.status == "unknown":
            limitations.append(f"{call.name}:unknown_telemetry")
    outcome = "insufficient_data"
    if ledger.records() and not any(r.execution_status == "unknown" for r in ledger.records()):
        outcome = "inconclusive"
    return InvestigationResult(
        request=request,
        context=context,
        knowledge_status="unused",
        evidence=ledger.records(),
        hypotheses=board.items(),
        outcome=outcome,  # type: ignore[arg-type]
        limitations=tuple(dict.fromkeys(limitations)),
        diagnostic_rounds=1 if calls else 0,
    )
