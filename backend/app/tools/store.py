"""Read-only access to synthetic ShopSphere telemetry. Never invent files."""

from __future__ import annotations

from pathlib import Path

from app.core.config import ROOT_DIR
from app.investigation.errors import ToolError
from app.schemas.investigation import ALLOWED_SCENARIOS

SCENARIO_ROOT = Path("data/scenarios")
FORBIDDEN_RELATIVE = (
    Path("data/scenarios/ground_truth"),
    Path("data/scenarios/specs"),
    Path("data/scenarios/catalog"),
    Path("data/evaluation"),
    Path("data/documents"),
)


def repo_root() -> Path:
    return ROOT_DIR.resolve()


def assert_scenario_id(incident_id: str) -> str:
    if incident_id not in ALLOWED_SCENARIOS:
        raise ToolError(
            f"incident_id is not a known telemetry scenario: {incident_id}",
            code="unknown_scenario",
        )
    return incident_id


def resolve_telemetry_path(relative: str) -> Path:
    if not relative or relative.startswith("/") or Path(relative).is_absolute():
        raise ToolError("telemetry path must be repository-relative", code="path_not_allowed")
    normalized = Path(relative)
    if ".." in normalized.parts:
        raise ToolError("path traversal is not allowed", code="path_not_allowed")
    posix = normalized.as_posix()
    for prefix in FORBIDDEN_RELATIVE:
        if posix == prefix.as_posix() or posix.startswith(prefix.as_posix() + "/"):
            raise ToolError("path is not diagnostic telemetry", code="path_not_allowed")
    if not posix.startswith("data/scenarios/"):
        raise ToolError("telemetry must live under data/scenarios/", code="path_not_allowed")
    if posix.startswith("data/scenarios/ground_truth/") or posix.startswith(
        "data/scenarios/generators/"
    ):
        raise ToolError(
            "ground-truth and generators are not diagnostic sources",
            code="path_not_allowed",
        )
    resolved = (repo_root() / normalized).resolve()
    root = repo_root()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ToolError("path escapes the repository", code="path_not_allowed") from exc
    return resolved


def telemetry_file(incident_id: str, *parts: str) -> tuple[str, Path | None]:
    """Return relative path and existing Path, or None if the snapshot has no such file."""
    assert_scenario_id(incident_id)
    relative = str(SCENARIO_ROOT.joinpath(*parts).as_posix())
    path = resolve_telemetry_path(relative)
    if not path.is_file():
        return relative, None
    return relative, path
