"""Evidence ledger. Interpretations are never stored as direct telemetry."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.investigation.errors import InvestigationError
from app.schemas.investigation import EvidenceRecord, ObservationKind


class EvidenceLedger:
    def __init__(self) -> None:
        self._records: list[EvidenceRecord] = []

    def next_id(self) -> str:
        return f"EVD-TOOL-{len(self._records) + 1:04d}"

    def add(
        self,
        *,
        tool_name: str,
        source_type: str,
        source_path: str,
        observation: dict[str, Any],
        observation_kind: ObservationKind,
        execution_status: str,
        original_evidence_ids: tuple[str, ...] = (),
        time_window_start: datetime | None = None,
        time_window_end: datetime | None = None,
        service: str | None = None,
        environment: str | None = None,
        limitations: tuple[str, ...] = (),
    ) -> EvidenceRecord:
        if observation_kind == "interpretation":
            raise InvestigationError(
                "interpretations must not be stored as telemetry evidence",
                code="interpretation_not_evidence",
            )
        if original_evidence_ids and any(
            not item.startswith("EVD-") for item in original_evidence_ids
        ):
            raise InvestigationError(
                "original evidence ids must use EVD-*",
                code="evidence_id_invalid",
            )
        record = EvidenceRecord(
            evidence_id=self.next_id(),
            tool_name=tool_name,
            source_type=source_type,
            source_path=source_path,
            original_evidence_ids=original_evidence_ids,
            observation=observation,
            observation_kind=observation_kind,
            time_window_start=time_window_start,
            time_window_end=time_window_end,
            service=service,
            environment=environment,
            execution_status=execution_status,  # type: ignore[arg-type]
            limitations=limitations,
        )
        self._records.append(record)
        return record

    def records(self) -> tuple[EvidenceRecord, ...]:
        return tuple(self._records)

    def get(self, evidence_id: str) -> EvidenceRecord | None:
        for record in self._records:
            if record.evidence_id == evidence_id:
                return record
        return None
