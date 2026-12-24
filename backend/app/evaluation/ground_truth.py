"""Load ShopSphere ground truth for scoring only. Never ingest or tool-read."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import ROOT_DIR
from app.investigation.errors import InvestigationError
from app.schemas.investigation import ALLOWED_SCENARIOS

GT_DIR = Path("data/scenarios/ground_truth")


class GroundTruth(BaseModel):
    model_config = ConfigDict(frozen=True)

    scenario_id: str
    title: str
    severity: str
    environment: str
    description: str
    expected_outcome: str
    primary_cause: str | None = None
    pass_if: tuple[str, ...] = ()
    fail_if: tuple[str, ...] = ()
    window_start: datetime | None = None
    window_end: datetime | None = None
    source_path: str


class InvestigationEvalCase(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    affected_service: str
    expected_tools: tuple[str, ...] = Field(min_length=1)
    must_not_confirm: bool = False


class InvestigationEvalDataset(BaseModel):
    model_config = ConfigDict(frozen=True)

    dataset_version: str
    kind: str
    notes: str = ""
    cases: tuple[InvestigationEvalCase, ...] = Field(min_length=1)


def _repo_root() -> Path:
    return ROOT_DIR.resolve()


def load_ground_truth(scenario_id: str) -> GroundTruth:
    if scenario_id not in ALLOWED_SCENARIOS:
        raise InvestigationError(f"unknown scenario {scenario_id}", code="unknown_scenario")
    relative = GT_DIR / f"{scenario_id}.yaml"
    path = _repo_root() / relative
    if not path.is_file():
        raise InvestigationError(f"ground truth missing: {relative}", code="gt_missing")
    resolved = path.resolve()
    allowed = (_repo_root() / GT_DIR).resolve()
    if not resolved.is_relative_to(allowed) or ".." in relative.parts:
        raise InvestigationError("ground truth path is not allowed", code="path_not_allowed")
    payload: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    criteria = payload.get("evaluation_criteria") or {}
    window = payload.get("window") or {}
    start = window.get("start")
    end = window.get("end")
    cause = payload.get("primary_cause")
    if cause is not None:
        cause = str(cause).strip()
    return GroundTruth(
        scenario_id=payload["scenario_id"],
        title=payload["title"],
        severity=str(payload["severity"]),
        environment=str(payload["environment"]),
        description=str(payload["description"]).strip(),
        expected_outcome=str(payload["expected_outcome"]),
        primary_cause=cause or None,
        pass_if=tuple(criteria.get("pass_if") or ()),
        fail_if=tuple(criteria.get("fail_if") or ()),
        window_start=datetime.fromisoformat(start.replace("Z", "+00:00")) if start else None,
        window_end=datetime.fromisoformat(end.replace("Z", "+00:00")) if end else None,
        source_path=str(relative),
    )


def load_investigation_eval_dataset(
    relative: Path | str = Path("data/evaluation/investigation/v1/cases.yaml"),
) -> InvestigationEvalDataset:
    path = _repo_root() / Path(relative)
    if not path.is_file():
        raise InvestigationError(
            f"evaluation dataset missing: {relative}",
            code="eval_dataset_missing",
        )
    payload: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return InvestigationEvalDataset.model_validate(payload)
