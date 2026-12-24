"""Phase 3: index lifecycle rules (no database)."""

import pytest
from app.rag.errors import IndexLifecycleError
from app.rag.persistence.lifecycle import assert_transition, retired_versions_beyond_retention
from app.rag.persistence.models import IndexVersionStatus


def test_allowed_transitions() -> None:
    assert_transition(IndexVersionStatus.BUILDING, IndexVersionStatus.VALIDATED)
    assert_transition(IndexVersionStatus.BUILDING, IndexVersionStatus.FAILED)
    assert_transition(IndexVersionStatus.VALIDATED, IndexVersionStatus.ACTIVE)
    assert_transition(IndexVersionStatus.ACTIVE, IndexVersionStatus.RETIRED)
    assert_transition(IndexVersionStatus.RETIRED, IndexVersionStatus.ACTIVE)


def test_illegal_transitions() -> None:
    with pytest.raises(IndexLifecycleError, match="cannot transition"):
        assert_transition(IndexVersionStatus.FAILED, IndexVersionStatus.ACTIVE)
    with pytest.raises(IndexLifecycleError, match="cannot transition"):
        assert_transition(IndexVersionStatus.BUILDING, IndexVersionStatus.ACTIVE)
    with pytest.raises(IndexLifecycleError, match="cannot transition"):
        assert_transition(IndexVersionStatus.ACTIVE, IndexVersionStatus.VALIDATED)


def test_retention_keeps_two_retired() -> None:
    class _Row:
        def __init__(self, version_number: int) -> None:
            self.version_number = version_number

    class _Fake:
        def __init__(self, rows: list[_Row]) -> None:
            self._rows = rows

        def scalars(self, _stmt):  # noqa: ANN001
            return self

        def all(self) -> list[_Row]:
            return self._rows

    rows = [_Row(i) for i in (5, 4, 3, 2)]
    session = _Fake(rows)
    surplus = retired_versions_beyond_retention(session, keep=2)  # type: ignore[arg-type]
    assert [v.version_number for v in surplus] == [3, 2]
