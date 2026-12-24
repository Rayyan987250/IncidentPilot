"""Validate investigation reports. Citations and evidence IDs must exist."""

from __future__ import annotations

import re

from app.investigation.errors import InvestigationError
from app.investigation.evidence import EvidenceLedger
from app.schemas.investigation import IncidentReport, InvestigationOutcome
from app.schemas.rag import KnowledgeContext

_K_RE = re.compile(r"^K([1-9]\d*)$")
_EVD_RE = re.compile(r"^EVD-")
_FORBIDDEN_REMEDIATION = (
    "kubectl",
    "restart production",
    "scale down production",
    "drop table",
    "delete from",
    "pg_terminate",
    "terraform apply",
    "execute sql",
)
_LEAK_MARKERS = (
    "primary_cause",
    "ground_truth",
    "eval_case",
    "expected_root_cause",
)


def _blob(report: IncidentReport) -> str:
    parts = [
        report.executive_summary,
        report.incident_scope,
        report.root_cause_assessment,
        *report.observed_symptoms,
        *report.recommended_next_steps,
        *report.limitations,
        *report.weakened_or_contradicted,
    ]
    return " ".join(parts).lower()


def validate_incident_report(
    report: IncidentReport,
    *,
    knowledge: KnowledgeContext | None,
    ledger: EvidenceLedger,
    allowed_outcomes: frozenset[InvestigationOutcome] | None = None,
) -> IncidentReport:
    known_k = {c.citation_id for c in knowledge.citations} if knowledge else set()
    known_evd = {row.evidence_id for row in ledger.records()}

    for citation_id in report.knowledge_citation_ids:
        if not _K_RE.fullmatch(citation_id):
            raise InvestigationError(
                f"knowledge citation {citation_id!r} is not a [K#] id",
                code="citation_invalid",
            )
        if citation_id.startswith("EVD"):
            raise InvestigationError(
                "knowledge citations cannot use EVD-*",
                code="citation_invalid",
            )
        if citation_id not in known_k:
            raise InvestigationError(
                f"unknown knowledge citation {citation_id}",
                code="citation_invalid",
            )

    for evidence_id in report.supporting_evidence_ids:
        if not _EVD_RE.match(evidence_id):
            raise InvestigationError(
                f"supporting id {evidence_id!r} is not EVD-*",
                code="evidence_id_invalid",
            )
        if evidence_id.startswith("K"):
            raise InvestigationError("evidence ids cannot use K#", code="evidence_id_invalid")
        if evidence_id not in known_evd:
            raise InvestigationError(
                f"unknown evidence id {evidence_id}",
                code="evidence_id_invalid",
            )
        record = ledger.get(evidence_id)
        if record is not None and record.execution_status != "ok":
            raise InvestigationError(
                "supporting evidence must be an observed diagnostic record",
                code="unsupported_rca",
            )

    if report.outcome in {"confirmed", "likely"} and not report.supporting_evidence_ids:
        raise InvestigationError(
            "confirmed/likely RCA requires supporting evidence",
            code="unsupported_rca",
        )
    if report.outcome in {"confirmed", "likely"} and not report.root_cause_assessment.strip():
        raise InvestigationError(
            "confirmed/likely RCA requires an assessment grounded in evidence",
            code="unsupported_rca",
        )

    if allowed_outcomes is not None and report.outcome not in allowed_outcomes:
        raise InvestigationError("report outcome is not allowed", code="unsupported_rca")

    blob = _blob(report)
    for marker in _LEAK_MARKERS:
        if marker in blob:
            raise InvestigationError("report must not leak evaluator ground truth", code="gt_leak")
    for phrase in _FORBIDDEN_REMEDIATION:
        if phrase in blob:
            raise InvestigationError(
                "report must not recommend production remediation",
                code="remediation_forbidden",
            )
    return report
