"""Investigation, diagnostic, and report contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rag import KnowledgeContext

ALLOWED_SERVICES = frozenset({"payment-service", "order-service", "notification-service"})
ALLOWED_ENVIRONMENTS = frozenset({"staging", "production"})
ALLOWED_SEVERITIES = frozenset({"sev-1", "sev-2", "sev-3", "unknown"})
ALLOWED_SCENARIOS = frozenset(
    {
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
)

ObservationKind = Literal["direct", "derived", "interpretation"]
HypothesisStatus = Literal[
    "proposed",
    "supported",
    "weakened",
    "contradicted",
    "unresolved",
]
InvestigationOutcome = Literal["confirmed", "likely", "inconclusive", "insufficient_data"]
ToolStatus = Literal["ok", "unknown", "error", "rejected"]
KnowledgeStatus = Literal["ready", "partial", "insufficient_context", "retrieval_failed", "unused"]


class IncidentRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    incident_id: str
    description: str
    affected_service: str | None = None
    environment: str | None = None
    time_window_start: datetime | None = None
    time_window_end: datetime | None = None
    severity: str | None = None
    additional_context: str | None = None


class InvestigationContext(BaseModel):
    model_config = ConfigDict(frozen=True)

    incident_id: str
    description: str
    environment: str | None
    severity: str | None
    time_window_start: datetime | None
    time_window_end: datetime | None
    potentially_affected_services: tuple[str, ...]
    known_symptoms: tuple[str, ...]
    missing_information: tuple[str, ...]
    cross_service_dependencies: tuple[str, ...]
    invented_time_window: bool = False


class ToolCall(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    evidence_id: str
    tool_name: str
    source_type: str
    source_path: str
    original_evidence_ids: tuple[str, ...] = ()
    observation: dict[str, Any]
    observation_kind: ObservationKind
    time_window_start: datetime | None = None
    time_window_end: datetime | None = None
    service: str | None = None
    environment: str | None = None
    execution_status: ToolStatus
    limitations: tuple[str, ...] = ()


class ToolExecutionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    tool_name: str
    status: ToolStatus
    evidence: tuple[EvidenceRecord, ...]
    error_code: str | None = None
    error_message: str | None = None


class Hypothesis(BaseModel):
    model_config = ConfigDict(frozen=True)

    hypothesis_id: str
    statement: str
    status: HypothesisStatus
    supporting_evidence_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    notes: str | None = None


class IncidentReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    executive_summary: str
    incident_scope: str
    observed_symptoms: tuple[str, ...]
    root_cause_assessment: str
    outcome: InvestigationOutcome
    supporting_evidence_ids: tuple[str, ...] = ()
    knowledge_citation_ids: tuple[str, ...] = ()
    weakened_or_contradicted: tuple[str, ...] = ()
    recommended_next_steps: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()


class DiagnosticPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    tool_calls: tuple[ToolCall, ...] = ()
    hypotheses: tuple[Hypothesis, ...] = ()
    stop: bool = False
    report: IncidentReport | None = None


class InvestigationResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    request: IncidentRequest
    context: InvestigationContext
    knowledge_status: KnowledgeStatus = "unused"
    evidence: tuple[EvidenceRecord, ...] = ()
    hypotheses: tuple[Hypothesis, ...] = ()
    outcome: InvestigationOutcome = "insufficient_data"
    limitations: tuple[str, ...] = ()
    diagnostic_rounds: int = 0
    report: IncidentReport | None = None
    knowledge: KnowledgeContext | None = None
    planner_id: str = "unknown"
    planner_mode: str = "unknown"
