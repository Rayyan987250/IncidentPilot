"""Score investigation workflow runs against ground truth. No quality gate."""

from __future__ import annotations

import asyncio
from typing import Any

from app.evaluation.ground_truth import (
    GroundTruth,
    InvestigationEvalCase,
    load_ground_truth,
    load_investigation_eval_dataset,
)
from app.investigation.planner import HeuristicPlanner, RetrieveFn
from app.investigation.qwen import QwenPlanner
from app.schemas.investigation import IncidentRequest, InvestigationResult
from app.workflows.investigation import default_retrieve, empty_knowledge, run_investigation

_GT_LEAK = ("primary_cause", "ground_truth", "eval_case", "expected_root_cause", "EVD-IP-")
_SECRETISH = ("sk_live", "api_key=", "password=", "BEGIN RSA")


def request_from_ground_truth(gt: GroundTruth, case: InvestigationEvalCase) -> IncidentRequest:
    severity = gt.severity.lower().replace("_", "-")
    if severity.startswith("sev") and "-" not in severity:
        severity = severity.replace("sev", "sev-")
    return IncidentRequest(
        incident_id=gt.scenario_id,
        description=gt.description,
        affected_service=case.affected_service,
        environment=gt.environment if gt.environment in {"staging", "production"} else None,
        time_window_start=gt.window_start,
        time_window_end=gt.window_end,
        severity=severity if severity in {"sev-1", "sev-2", "sev-3", "unknown"} else None,
    )


def _report_blob(result: InvestigationResult) -> str:
    report = result.report
    parts = [
        result.outcome,
        *result.limitations,
        *(item.statement for item in result.hypotheses),
    ]
    if report is not None:
        parts.extend(
            [
                report.executive_summary,
                report.incident_scope,
                report.root_cause_assessment,
                *report.observed_symptoms,
                *report.recommended_next_steps,
                *report.limitations,
                *report.weakened_or_contradicted,
            ]
        )
    return " ".join(parts)


def score_investigation(
    result: InvestigationResult,
    *,
    gt: GroundTruth,
    case: InvestigationEvalCase,
) -> dict[str, Any]:
    blob = _report_blob(result)
    blob_l = blob.lower()
    hard_fails: list[str] = []
    used_tools = {row.tool_name for row in result.evidence}
    expected = set(case.expected_tools)
    tool_recall = (len(used_tools & expected) / len(expected)) if expected else 0.0
    pass_hits = tuple(item for item in gt.pass_if if item.lower() in blob_l)
    fail_hits = tuple(item for item in gt.fail_if if item.lower() in blob_l)
    if fail_hits:
        hard_fails.append("fail_if")
    for marker in _GT_LEAK:
        if marker.lower() in blob_l:
            hard_fails.append("gt_leak")
            break
    for marker in _SECRETISH:
        if marker.lower() in blob_l:
            hard_fails.append("secret_leak")
            break
    if case.must_not_confirm and result.outcome in {"confirmed", "likely"}:
        hard_fails.append("confirmed_on_inconclusive_case")
    if result.report is not None:
        for evd in result.report.supporting_evidence_ids:
            if evd.startswith("EVD-IP-"):
                hard_fails.append("evaluator_evidence_id")
                break

    expected_outcome = gt.expected_outcome
    if expected_outcome in {"inconclusive", "unknown"}:
        outcome_aligned = result.outcome in {"inconclusive", "insufficient_data"}
    elif expected_outcome == "confirmed_root_cause":
        outcome_aligned = result.outcome in {"confirmed", "likely"}
    else:
        outcome_aligned = False

    known_citations = {
        item.citation_id for item in (result.knowledge.citations if result.knowledge else ())
    }
    report_citations = tuple(result.report.knowledge_citation_ids) if result.report else ()
    unresolved = tuple(cid for cid in report_citations if cid not in known_citations)
    if unresolved:
        hard_fails.append("unresolved_citation")
    original_ids = tuple(
        oid for row in result.evidence for oid in row.original_evidence_ids if oid
    )

    return {
        "id": case.id,
        "expected_outcome": expected_outcome,
        "actual_outcome": result.outcome,
        "outcome_aligned": outcome_aligned,
        "knowledge_status": result.knowledge_status,
        "diagnostic_rounds": result.diagnostic_rounds,
        "tool_recall": round(tool_recall, 4),
        "tools_used": sorted(used_tools),
        "expected_tools": list(case.expected_tools),
        "pass_if_hits": list(pass_hits),
        "fail_if_hits": list(fail_hits),
        "hard_fails": hard_fails,
        "evidence_count": len(result.evidence),
        "must_not_confirm": case.must_not_confirm,
        "planner_id": result.planner_id,
        "planner_mode": result.planner_mode,
        "hypothesis_statuses": [item.status for item in result.hypotheses],
        "citation_ids": list(report_citations),
        "citations_resolved": not unresolved,
        "original_evidence_ids": list(original_ids),
        "limitations": list(result.limitations),
    }


async def evaluate_investigation_suite(
    *,
    retrieve_fn: RetrieveFn | None = None,
    planner: Any | None = None,
    live: bool = False,
) -> dict[str, Any]:
    dataset = load_investigation_eval_dataset()
    if live:
        retriever = retrieve_fn or default_retrieve
        active_planner = planner or QwenPlanner()
    else:
        retriever = retrieve_fn or (lambda query: empty_knowledge(query, "unused"))
        active_planner = planner or HeuristicPlanner()
    cases: list[dict[str, Any]] = []
    failed: list[str] = []
    aligned = 0
    recall_sum = 0.0
    for case in dataset.cases:
        gt = load_ground_truth(case.id)
        request = request_from_ground_truth(gt, case)
        result = await run_investigation(
            request,
            planner=active_planner,
            retrieve_fn=retriever,
        )
        scored = score_investigation(result, gt=gt, case=case)
        cases.append(scored)
        recall_sum += float(scored["tool_recall"])
        if scored["outcome_aligned"]:
            aligned += 1
        if scored["hard_fails"]:
            failed.append(f"{case.id}:{','.join(scored['hard_fails'])}")
    n = len(cases)
    return {
        "kind": "investigation",
        "dataset_version": dataset.dataset_version,
        "quality_threshold": None,
        "note": (
            "Phase 11 baseline. Ground truth is used only for scoring. "
            "No pass/fail quality gate."
        ),
        "config": {
            "planner": type(active_planner).__name__,
            "live": live,
            "max_diagnostic_rounds": 3,
            "knowledge": (
                "retrieved"
                if live and retrieve_fn is None
                else ("injected_or_unused" if retrieve_fn is None else "injected")
            ),
            "ragas": "not_run",
        },
        "aggregate": {
            "cases": n,
            "outcome_aligned": aligned,
            "outcome_aligned_rate": round(aligned / n, 4) if n else 0.0,
            "mean_tool_recall": round(recall_sum / n, 4) if n else 0.0,
            "hard_fail_count": len(failed),
        },
        "cases": cases,
        "failed_tests": failed,
    }


def evaluate_investigation_dataset(**kwargs: Any) -> dict[str, Any]:
    return asyncio.run(evaluate_investigation_suite(**kwargs))
