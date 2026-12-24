"""One LlamaIndex Workflow for intake, RAG, tools, and a validated report."""

from __future__ import annotations

import asyncio
import contextvars
import inspect
import logging

from llama_index.core.workflow import Workflow, step

from app.investigation.context import build_investigation_context
from app.investigation.errors import InvestigationError, ToolError
from app.investigation.evidence import EvidenceLedger
from app.investigation.hypotheses import HypothesisBoard
from app.investigation.planner import (
    MAX_DIAGNOSTIC_ROUNDS,
    InvestigationPlanner,
    RetrieveFn,
    apply_hypotheses,
    filter_allowlisted_calls,
    tool_call_key,
)
from app.investigation.qwen import default_live_planner
from app.investigation.rca import build_evidence_report
from app.investigation.report import validate_incident_report
from app.observability.tracing import app_span
from app.rag.context.assemble import assemble_knowledge_context
from app.rag.errors import RetrievalError
from app.rag.retrieval.service import retrieve
from app.schemas.investigation import (
    IncidentReport,
    IncidentRequest,
    InvestigationContext,
    InvestigationResult,
)
from app.schemas.rag import KnowledgeContext
from app.tools.execute import execute_tool
from app.workflows.events import InvestigationStart, InvestigationStop, KnowledgeReady, RoundReady

TIMEOUT_SECONDS = 300.0
_log = logging.getLogger("incidentpilot.investigation")


def empty_knowledge(query: str, status: str) -> KnowledgeContext:
    return KnowledgeContext(
        query=query,
        status=status,
        index_version_id="none",
        index_version_number=0,
        reranker_id="none",
        passages=(),
        citations=(),
        rejected=(),
        token_count=0,
        target_tokens=3000,
        max_tokens=4000,
        conflicts_preserved=False,
        assembled_text="",
    )


def default_retrieve(query: str) -> KnowledgeContext:
    result = retrieve(query)
    return assemble_knowledge_context(result)


def _normalized_request(request: IncidentRequest, context: InvestigationContext) -> IncidentRequest:
    return request.model_copy(
        update={
            "time_window_start": context.time_window_start,
            "time_window_end": context.time_window_end,
        }
    )


class InvestigationWorkflow(Workflow):
    def __init__(
        self,
        *,
        planner: InvestigationPlanner | None = None,
        retrieve_fn: RetrieveFn | None = None,
        timeout: float | None = TIMEOUT_SECONDS,
    ) -> None:
        super().__init__(timeout=timeout)
        self._planner = planner or default_live_planner()
        self._retrieve = retrieve_fn

    @step(num_workers=1)
    async def intake(self, ev: InvestigationStart) -> KnowledgeReady:
        with app_span(
            "investigation.intake",
            {"investigation.incident_id": ev.request.incident_id, "workflow.stage": "intake"},
        ):
            context = build_investigation_context(ev.request)
            request = _normalized_request(ev.request, context)
            knowledge, limitations = await self._load_knowledge(request, context)
            return KnowledgeReady(
                request=request,
                context=context,
                knowledge=knowledge,
                ledger=EvidenceLedger(),
                board=HypothesisBoard(),
                limitations=tuple(limitations),
            )

    @step(num_workers=1)
    async def plan_and_execute(
        self, ev: KnowledgeReady | RoundReady
    ) -> RoundReady | InvestigationStop:
        round_index = ev.round_index
        limitations = list(ev.limitations)
        if round_index >= MAX_DIAGNOSTIC_ROUNDS or (isinstance(ev, RoundReady) and ev.force_stop):
            limitations.append("three_round_limit")
            return self._finish(ev, limitations, round_index)

        with app_span(
            "investigation.plan",
            {
                "investigation.incident_id": ev.request.incident_id,
                "workflow.stage": "planning",
                "workflow.round": round_index,
                "rag.status": ev.knowledge.status,
                "rag.index_version": ev.knowledge.index_version_number,
            },
        ):
            ctx = contextvars.copy_context()
            plan = await asyncio.to_thread(
                ctx.run,
                self._planner.plan,
                request=ev.request,
                context=ev.context,
                knowledge=ev.knowledge,
                ledger=ev.ledger,
                board=ev.board,
                round_index=round_index,
            )
        mode = getattr(self._planner, "last_mode", getattr(self._planner, "planner_id", "unknown"))
        if mode == "heuristic_fallback":
            limitations.append("planner_fallback_heuristic")
            error = getattr(self._planner, "last_error", None)
            if error:
                limitations.append(f"planner_error:{error}")
        apply_hypotheses(ev.board, plan.hypotheses)
        accepted, rejected = filter_allowlisted_calls(plan.tool_calls)
        limitations.extend(rejected)
        seen = set(ev.seen)
        executed = 0
        for call in accepted:
            key = tool_call_key(call)
            if key in seen:
                limitations.append(f"duplicate_tool_call:{call.name}")
                continue
            seen.add(key)
            try:
                with app_span(
                    "investigation.tool",
                    {
                        "investigation.incident_id": ev.request.incident_id,
                        "tool.name": call.name,
                        "workflow.stage": "tool_execution",
                    },
                ):
                    tool_ctx = contextvars.copy_context()
                    result = await asyncio.to_thread(tool_ctx.run, execute_tool, call, ev.ledger)
            except ToolError as exc:
                limitations.append(f"{exc.code}:{call.name}")
                continue
            if result.status == "unknown":
                limitations.append(f"{call.name}:unknown_telemetry")
            executed += 1
        next_round = round_index + 1
        if next_round >= MAX_DIAGNOSTIC_ROUNDS:
            limitations.append("three_round_limit")
        stop = (
            plan.stop
            or next_round >= MAX_DIAGNOSTIC_ROUNDS
            or executed == 0
        )
        if stop:
            rounds_done = round_index + (1 if executed else 0)
            return self._finish(
                ev,
                limitations,
                rounds_done,
                draft=plan.report,
            )
        return RoundReady(
            request=ev.request,
            context=ev.context,
            knowledge=ev.knowledge,
            ledger=ev.ledger,
            board=ev.board,
            limitations=tuple(dict.fromkeys(limitations)),
            round_index=next_round,
            seen=tuple(seen),
            force_stop=False,
        )

    async def _load_knowledge(
        self,
        request: IncidentRequest,
        context: InvestigationContext,
    ) -> tuple[KnowledgeContext, list[str]]:
        query = f"{request.description}\n{request.additional_context or ''}".strip()
        with app_span(
            "investigation.retrieve",
            {"investigation.incident_id": request.incident_id, "workflow.stage": "rag"},
        ):
            try:
                if self._retrieve is None:
                    knowledge = default_retrieve(query)
                else:
                    knowledge = self._retrieve(query)
                if inspect.isawaitable(knowledge):
                    knowledge = await knowledge
            except RetrievalError as exc:
                _log.warning("knowledge retrieval failed code=%s", exc.code)
                return empty_knowledge(query, "retrieval_failed"), [
                    *context.missing_information,
                    "knowledge_retrieval_failed",
                    f"retrieval_error:{exc.code}",
                ]
            except Exception as exc:
                _log.warning("knowledge retrieval failed type=%s", type(exc).__name__)
                return empty_knowledge(query, "retrieval_failed"), [
                    *context.missing_information,
                    "knowledge_retrieval_failed",
                    f"retrieval_error:{type(exc).__name__}",
                ]
        status = knowledge.status
        mapped = status if status in {
            "ready",
            "partial",
            "insufficient_context",
            "retrieval_failed",
            "unused",
        } else "partial"
        limitations = list(context.missing_information)
        if mapped == "partial":
            limitations.append("partial_knowledge_context")
        if mapped == "retrieval_failed":
            limitations.append("knowledge_retrieval_failed")
        if mapped == "insufficient_context":
            limitations.append("insufficient_knowledge_context")
        if mapped != status:
            knowledge = knowledge.model_copy(update={"status": mapped})
        return knowledge, limitations

    def _finish(
        self,
        ev: KnowledgeReady | RoundReady,
        limitations: list[str],
        rounds: int,
        draft: IncidentReport | None = None,
    ) -> InvestigationStop:
        knowledge_status = ev.knowledge.status  # type: ignore[assignment]
        if knowledge_status not in {
            "ready",
            "partial",
            "insufficient_context",
            "retrieval_failed",
            "unused",
        }:
            knowledge_status = "partial"
        outcome = "insufficient_data"
        report = draft
        with app_span(
            "investigation.report",
            {
                "investigation.incident_id": ev.request.incident_id,
                "workflow.stage": "report_validation",
            },
        ):
            if report is not None:
                try:
                    report = validate_incident_report(
                        report,
                        knowledge=ev.knowledge,
                        ledger=ev.ledger,
                    )
                    outcome = report.outcome
                    limitations.extend(report.limitations)
                except InvestigationError as exc:
                    limitations.append(exc.code)
                    outcome = "insufficient_data"
                    report = IncidentReport(
                        executive_summary=ev.request.description.strip()[:400],
                        incident_scope=ev.context.incident_id,
                        observed_symptoms=ev.context.known_symptoms,
                        root_cause_assessment=(
                            "Proposed RCA was rejected; citations or evidence did not support it."
                        ),
                        outcome="insufficient_data",
                        limitations=tuple(dict.fromkeys([*limitations, exc.code])),
                    )
            elif ev.ledger.records():
                report = build_evidence_report(
                    request_description=ev.request.description,
                    context=ev.context,
                    ledger=ev.ledger,
                    knowledge=ev.knowledge,
                )
                try:
                    report = validate_incident_report(
                        report,
                        knowledge=ev.knowledge,
                        ledger=ev.ledger,
                    )
                    outcome = report.outcome
                    limitations.extend(report.limitations)
                except InvestigationError as exc:
                    limitations.append(exc.code)
                    outcome = "inconclusive"
        planner_id = getattr(self._planner, "planner_id", type(self._planner).__name__)
        planner_mode = getattr(self._planner, "last_mode", planner_id)
        result = InvestigationResult(
            request=ev.request,
            context=ev.context,
            knowledge_status=knowledge_status,  # type: ignore[arg-type]
            evidence=ev.ledger.records(),
            hypotheses=ev.board.items(),
            outcome=outcome,  # type: ignore[arg-type]
            limitations=tuple(dict.fromkeys(limitations)),
            diagnostic_rounds=min(rounds, MAX_DIAGNOSTIC_ROUNDS),
            report=report,
            knowledge=ev.knowledge,
            planner_id=str(planner_id),
            planner_mode=str(planner_mode),
        )
        return InvestigationStop(investigation=result)


async def run_investigation(
    request: IncidentRequest,
    *,
    planner: InvestigationPlanner | None = None,
    retrieve_fn: RetrieveFn | None = None,
    timeout: float | None = TIMEOUT_SECONDS,
) -> InvestigationResult:
    workflow = InvestigationWorkflow(planner=planner, retrieve_fn=retrieve_fn, timeout=timeout)
    with app_span(
        "investigation.run",
        {"investigation.incident_id": request.incident_id, "workflow.stage": "run"},
    ):
        handler = workflow.run(request=request)
        stop = await handler
    if isinstance(stop, InvestigationResult):
        return stop
    result = getattr(stop, "investigation", getattr(stop, "result", stop))
    if not isinstance(result, InvestigationResult):
        raise InvestigationError(
            "workflow did not return InvestigationResult",
            code="workflow_failed",
        )
    return result
