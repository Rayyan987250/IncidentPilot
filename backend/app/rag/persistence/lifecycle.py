"""Immutable index snapshots: building → validated → active → retired."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.rag.errors import IndexLifecycleError
from app.rag.persistence.models import (
    EMBEDDING_DIMENSION,
    IndexVersionStatus,
    IngestionRunStatus,
    RagIndexVersion,
    RagIngestionRun,
)

PIPELINE_VERSION = "rag-phase4"
RETIRED_VERSIONS_TO_KEEP = 2

_TRANSITIONS: dict[IndexVersionStatus, frozenset[IndexVersionStatus]] = {
    IndexVersionStatus.BUILDING: frozenset(
        {IndexVersionStatus.VALIDATED, IndexVersionStatus.FAILED}
    ),
    IndexVersionStatus.VALIDATED: frozenset(
        {IndexVersionStatus.ACTIVE, IndexVersionStatus.FAILED}
    ),
    IndexVersionStatus.ACTIVE: frozenset({IndexVersionStatus.RETIRED}),
    IndexVersionStatus.RETIRED: frozenset({IndexVersionStatus.ACTIVE}),
    IndexVersionStatus.FAILED: frozenset(),
}


def utcnow() -> datetime:
    return datetime.now(UTC)


def assert_transition(current: IndexVersionStatus, target: IndexVersionStatus) -> None:
    if target not in _TRANSITIONS[current]:
        raise IndexLifecycleError(
            f"cannot transition index from {current.value} to {target.value}",
            code="illegal_transition",
        )


def next_version_number(session: Session) -> int:
    current = session.scalar(select(func.coalesce(func.max(RagIndexVersion.version_number), 0)))
    return int(current or 0) + 1


def create_building_version(
    session: Session,
    *,
    embedding_provider: str,
    embedding_model: str,
    embedding_dimension: int,
    embedding_config_fingerprint: str,
    chunking_strategy: str,
    pipeline_version: str,
    registry_hash: str,
    embedding_model_digest: str | None = None,
    input_template: str = "",
    normalization_config: str = "",
    distance_metric: str = "cosine",
    chunking_config: dict[str, Any] | None = None,
) -> RagIndexVersion:
    if embedding_dimension != EMBEDDING_DIMENSION:
        raise IndexLifecycleError(
            f"embedding_dimension must be {EMBEDDING_DIMENSION} (measured EmbeddingGemma)",
            code="incompatible_embedding_dimension",
        )
    version = RagIndexVersion(
        version_number=next_version_number(session),
        status=IndexVersionStatus.BUILDING,
        embedding_provider=embedding_provider,
        embedding_model=embedding_model,
        embedding_model_digest=embedding_model_digest,
        embedding_dimension=embedding_dimension,
        embedding_config_fingerprint=embedding_config_fingerprint,
        input_template=input_template,
        normalization_config=normalization_config,
        distance_metric=distance_metric,
        chunking_strategy=chunking_strategy,
        chunking_config=chunking_config or {},
        pipeline_version=pipeline_version,
        registry_hash=registry_hash,
    )
    session.add(version)
    session.flush()
    return version


def start_ingestion_run(
    session: Session,
    *,
    registry_hash: str,
    trigger_source: str = "cli",
    registry_snapshot: dict[str, Any] | None = None,
    index_version_id: uuid.UUID | None = None,
) -> RagIngestionRun:
    run = RagIngestionRun(
        index_version_id=index_version_id,
        status=IngestionRunStatus.RUNNING,
        trigger_source=trigger_source,
        registry_hash=registry_hash,
        registry_snapshot=registry_snapshot or {},
    )
    session.add(run)
    session.flush()
    return run


def mark_run_failed(session: Session, run: RagIngestionRun, error_details: str) -> None:
    run.status = IngestionRunStatus.FAILED
    run.error_details = error_details
    run.completed_at = utcnow()
    if run.index_version_id:
        version = session.get(RagIndexVersion, run.index_version_id, with_for_update=True)
        if version and version.status == IndexVersionStatus.BUILDING:
            assert_transition(version.status, IndexVersionStatus.FAILED)
            version.status = IndexVersionStatus.FAILED


def mark_run_succeeded(session: Session, run: RagIngestionRun) -> None:
    run.status = IngestionRunStatus.SUCCEEDED
    run.completed_at = utcnow()
    run.error_details = None


def mark_validated(session: Session, version_id: uuid.UUID) -> RagIndexVersion:
    version = session.get(RagIndexVersion, version_id, with_for_update=True)
    if version is None:
        raise IndexLifecycleError("index version not found", code="version_not_found")
    assert_transition(version.status, IndexVersionStatus.VALIDATED)
    version.status = IndexVersionStatus.VALIDATED
    return version


def activate_version(session: Session, version_id: uuid.UUID) -> RagIndexVersion:
    """Retire the current active version and activate a validated candidate in one transaction."""
    candidate = session.get(RagIndexVersion, version_id, with_for_update=True)
    if candidate is None:
        raise IndexLifecycleError("index version not found", code="version_not_found")
    assert_transition(candidate.status, IndexVersionStatus.ACTIVE)
    if candidate.status != IndexVersionStatus.VALIDATED:
        raise IndexLifecycleError(
            "only a validated candidate may be activated",
            code="not_eligible_for_activation",
        )
    now = utcnow()
    current_active = session.scalar(
        select(RagIndexVersion)
        .where(RagIndexVersion.status == IndexVersionStatus.ACTIVE)
        .with_for_update()
    )
    if current_active is not None:
        assert_transition(current_active.status, IndexVersionStatus.RETIRED)
        current_active.status = IndexVersionStatus.RETIRED
        current_active.retired_at = now
        session.flush()
    candidate.status = IndexVersionStatus.ACTIVE
    candidate.activated_at = now
    session.flush()
    return candidate


def rollback_to_retired(session: Session, version_id: uuid.UUID) -> RagIndexVersion:
    """Reactivate a retained retired snapshot; current active becomes retired."""
    target = session.get(RagIndexVersion, version_id, with_for_update=True)
    if target is None:
        raise IndexLifecycleError("index version not found", code="version_not_found")
    if target.status != IndexVersionStatus.RETIRED:
        raise IndexLifecycleError(
            "rollback target must be a retired version",
            code="not_retired",
        )
    assert_transition(target.status, IndexVersionStatus.ACTIVE)
    now = utcnow()
    current_active = session.scalar(
        select(RagIndexVersion)
        .where(RagIndexVersion.status == IndexVersionStatus.ACTIVE)
        .with_for_update()
    )
    if current_active is not None:
        assert_transition(current_active.status, IndexVersionStatus.RETIRED)
        current_active.status = IndexVersionStatus.RETIRED
        current_active.retired_at = now
        session.flush()
    target.status = IndexVersionStatus.ACTIVE
    target.activated_at = now
    target.retired_at = None
    session.flush()
    return target


def get_active_version(session: Session) -> RagIndexVersion | None:
    return session.scalar(
        select(RagIndexVersion).where(RagIndexVersion.status == IndexVersionStatus.ACTIVE)
    )


def retired_versions_beyond_retention(
    session: Session,
    *,
    keep: int = RETIRED_VERSIONS_TO_KEEP,
) -> list[RagIndexVersion]:
    """Identify surplus retired snapshots. Does not delete."""
    retired = session.scalars(
        select(RagIndexVersion)
        .where(RagIndexVersion.status == IndexVersionStatus.RETIRED)
        .order_by(
            RagIndexVersion.retired_at.desc().nullslast(),
            RagIndexVersion.version_number.desc(),
        )
    ).all()
    return list(retired[keep:])
