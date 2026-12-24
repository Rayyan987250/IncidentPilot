import pytest
from app.evaluation.ground_truth import load_ground_truth, load_investigation_eval_dataset
from app.evaluation.investigation import (
    evaluate_investigation_suite,
    request_from_ground_truth,
    score_investigation,
)
from app.investigation.context import build_investigation_context
from app.investigation.errors import ToolError
from app.rag.errors import DocumentNotAllowedError
from app.rag.ingestion.registry import assert_ingest_path, repo_root
from app.schemas.investigation import IncidentReport, InvestigationResult
from app.tools.store import resolve_telemetry_path
from app.workflows.investigation import empty_knowledge


def test_ground_truth_is_not_ingested_or_tooled() -> None:
    with pytest.raises(DocumentNotAllowedError):
        assert_ingest_path(
            "data/scenarios/ground_truth/IP-01-A.yaml",
            root=repo_root(),
            registered_paths=frozenset(),
        )
    with pytest.raises(ToolError):
        resolve_telemetry_path("data/scenarios/ground_truth/IP-01-A.yaml")


def test_eval_dataset_covers_all_scenarios() -> None:
    dataset = load_investigation_eval_dataset()
    ids = {case.id for case in dataset.cases}
    assert ids == {
        "IP-01-A",
        "IP-01-B",
        "IP-01-C",
        "IP-01-D",
        "IP-01-E",
        "IP-02",
        "IP-03",
        "IP-04",
        "IP-05",
    }
    ip05 = next(case for case in dataset.cases if case.id == "IP-05")
    assert ip05.must_not_confirm is True
    gt = load_ground_truth("IP-05")
    assert gt.expected_outcome == "inconclusive"
    request = request_from_ground_truth(gt, ip05)
    assert "injected_failure" not in request.description
    assert request.incident_id == "IP-05"


def test_inconclusive_case_rejects_confirmed_rca() -> None:
    dataset = load_investigation_eval_dataset()
    case = next(item for item in dataset.cases if item.id == "IP-05")
    gt = load_ground_truth("IP-05")
    request = request_from_ground_truth(gt, case)
    result = InvestigationResult(
        request=request,
        context=build_investigation_context(request),
        outcome="confirmed",
        report=IncidentReport(
            executive_summary="Confirmed PayOrbis outage.",
            incident_scope="IP-05",
            observed_symptoms=("checkout errors",),
            root_cause_assessment="Definitely PayOrbis.",
            outcome="confirmed",
            supporting_evidence_ids=("EVD-TOOL-0001",),
        ),
    )
    scored = score_investigation(result, gt=gt, case=case)
    assert "confirmed_on_inconclusive_case" in scored["hard_fails"]
    assert scored["outcome_aligned"] is False


def test_gt_evidence_ids_in_report_are_hard_fail() -> None:
    dataset = load_investigation_eval_dataset()
    case = next(item for item in dataset.cases if item.id == "IP-01-A")
    gt = load_ground_truth("IP-01-A")
    request = request_from_ground_truth(gt, case)
    result = InvestigationResult(
        request=request,
        context=build_investigation_context(request),
        outcome="likely",
        report=IncidentReport(
            executive_summary="Pool exhaustion.",
            incident_scope="IP-01-A",
            observed_symptoms=("timeouts",),
            root_cause_assessment="Application pool.",
            outcome="likely",
            supporting_evidence_ids=("EVD-IP-01-A-MET-001",),
        ),
    )
    scored = score_investigation(result, gt=gt, case=case)
    assert "evaluator_evidence_id" in scored["hard_fails"]
    assert scored["citations_resolved"] is True


def test_unresolved_report_citation_is_hard_fail() -> None:
    dataset = load_investigation_eval_dataset()
    case = next(item for item in dataset.cases if item.id == "IP-01-A")
    gt = load_ground_truth("IP-01-A")
    request = request_from_ground_truth(gt, case)
    result = InvestigationResult(
        request=request,
        context=build_investigation_context(request),
        outcome="likely",
        report=IncidentReport(
            executive_summary="Pool exhaustion.",
            incident_scope="IP-01-A",
            observed_symptoms=("timeouts",),
            root_cause_assessment="Application pool.",
            outcome="likely",
            supporting_evidence_ids=("EVD-TOOL-0001",),
            knowledge_citation_ids=("K9",),
        ),
    )
    scored = score_investigation(result, gt=gt, case=case)
    assert "unresolved_citation" in scored["hard_fails"]
    assert scored["citations_resolved"] is False


@pytest.mark.asyncio
async def test_investigation_eval_suite_heuristic_baseline() -> None:
    payload = await evaluate_investigation_suite(
        retrieve_fn=lambda query: empty_knowledge(query, "unused"),
    )
    assert payload["dataset_version"] == "investigation-eval-v1"
    assert payload["quality_threshold"] is None
    assert payload["aggregate"]["cases"] == 9
    ip05 = next(item for item in payload["cases"] if item["id"] == "IP-05")
    assert ip05["actual_outcome"] in {"inconclusive", "insufficient_data"}
    assert "confirmed_on_inconclusive_case" not in ip05["hard_fails"]
    assert all("evaluator_evidence_id" not in item["hard_fails"] for item in payload["cases"])
    assert all("gt_leak" not in item["hard_fails"] for item in payload["cases"])
