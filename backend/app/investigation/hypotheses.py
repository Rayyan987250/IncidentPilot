"""Hypothesis records. Statuses only — no invented confidence percentages."""

from __future__ import annotations

from app.investigation.errors import InvestigationError
from app.schemas.investigation import Hypothesis, HypothesisStatus


class HypothesisBoard:
    def __init__(self) -> None:
        self._items: list[Hypothesis] = []

    def add(
        self,
        statement: str,
        *,
        status: HypothesisStatus = "proposed",
        supporting_evidence_ids: tuple[str, ...] = (),
        contradicting_evidence_ids: tuple[str, ...] = (),
        notes: str | None = None,
    ) -> Hypothesis:
        if not statement.strip():
            raise InvestigationError("hypothesis statement is empty", code="invalid_hypothesis")
        item = Hypothesis(
            hypothesis_id=f"HYP-{len(self._items) + 1:03d}",
            statement=statement.strip(),
            status=status,
            supporting_evidence_ids=supporting_evidence_ids,
            contradicting_evidence_ids=contradicting_evidence_ids,
            notes=notes,
        )
        self._items.append(item)
        return item

    def replace(self, item: Hypothesis) -> Hypothesis:
        for index, existing in enumerate(self._items):
            if existing.hypothesis_id == item.hypothesis_id:
                self._items[index] = item
                return item
        self._items.append(item)
        return item

    def items(self) -> tuple[Hypothesis, ...]:
        return tuple(self._items)
