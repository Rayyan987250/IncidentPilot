import pytest
from app.investigation.errors import InvestigationError
from app.investigation.evidence import EvidenceLedger
from app.investigation.report import validate_incident_report
from app.schemas.investigation import IncidentReport
from app.schemas.rag import KnowledgeCitation, KnowledgeContext


def _knowledge(*ids: str) -> KnowledgeContext:
    citations = tuple(
        KnowledgeCitation(
            citation_id=cid,
            document_id="doc-1",
            title="Pool runbook",
            document_type="runbook",
            source_path="data/documents/runbooks/pool.md",
            section_title="Pool",
            chunk_id=f"c-{cid}",
            chunk_index=index,
            source_start_line=1,
            source_end_line=2,
            index_version_id="v1",
            index_version_number=1,
        )
        for index, cid in enumerate(ids)
    )
    return KnowledgeContext(
        query="pool",
        status="ready",
        index_version_id="v1",
        index_version_number=1,
        reranker_id="noop",
        passages=(),
        citations=citations,
        rejected=(),
        token_count=1,
        target_tokens=3000,
        max_tokens=4000,
        conflicts_preserved=False,
        assembled_text="",
    )


def _report(**kwargs: object) -> IncidentReport:
    payload = {
        "executive_summary": "Checkout timeouts on payment-service.",
        "incident_scope": "IP-01-A",
        "observed_symptoms": ("timeouts",),
        "root_cause_assessment": "Pool overflow is a supported hypothesis.",
        "outcome": "inconclusive",
        "supporting_evidence_ids": (),
        "knowledge_citation_ids": (),
        "recommended_next_steps": ("Review lab telemetry.",),
        "limitations": (),
    }
    payload.update(kwargs)
    return IncidentReport(**payload)  # type: ignore[arg-type]


def test_unknown_knowledge_citation_rejected() -> None:
    ledger = EvidenceLedger()
    with pytest.raises(InvestigationError) as exc:
        validate_incident_report(
            _report(knowledge_citation_ids=("K99",)),
            knowledge=_knowledge("K1"),
            ledger=ledger,
        )
    assert exc.value.code == "citation_invalid"


def test_evd_cannot_be_knowledge_citation() -> None:
    ledger = EvidenceLedger()
    with pytest.raises(InvestigationError) as exc:
        validate_incident_report(
            _report(knowledge_citation_ids=("EVD-TOOL-0001",)),
            knowledge=_knowledge("K1"),
            ledger=ledger,
        )
    assert exc.value.code == "citation_invalid"


def test_confirmed_without_evidence_rejected() -> None:
    ledger = EvidenceLedger()
    with pytest.raises(InvestigationError) as exc:
        validate_incident_report(
            _report(outcome="confirmed", supporting_evidence_ids=()),
            knowledge=_knowledge(),
            ledger=ledger,
        )
    assert exc.value.code == "unsupported_rca"


def test_unknown_evidence_id_rejected() -> None:
    ledger = EvidenceLedger()
    with pytest.raises(InvestigationError) as exc:
        validate_incident_report(
            _report(supporting_evidence_ids=("EVD-TOOL-9999",), outcome="likely"),
            knowledge=_knowledge(),
            ledger=ledger,
        )
    assert exc.value.code == "evidence_id_invalid"


def test_production_remediation_rejected() -> None:
    ledger = EvidenceLedger()
    with pytest.raises(InvestigationError) as exc:
        validate_incident_report(
            _report(recommended_next_steps=("kubectl rollout restart payment",)),
            knowledge=_knowledge(),
            ledger=ledger,
        )
    assert exc.value.code == "remediation_forbidden"
