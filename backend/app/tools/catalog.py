"""Map telemetry source files to catalog evidence IDs. Catalog is not ground truth."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.core.config import ROOT_DIR
from app.investigation.errors import ToolError

_CATALOG_FILES = (
    "data/scenarios/catalog/evidence-manifest.json",
    "data/scenarios/catalog/evidence-manifest-ip01.json",
    "data/scenarios/catalog/evidence-manifest-ip02-05.json",
)


def _catalog_path(relative: str) -> Path:
    if relative not in _CATALOG_FILES:
        raise ToolError("catalog path is not allowlisted", code="path_not_allowed")
    resolved = (ROOT_DIR / relative).resolve()
    catalog_root = (ROOT_DIR / "data/scenarios/catalog").resolve()
    try:
        resolved.relative_to(catalog_root)
    except ValueError as exc:
        raise ToolError("catalog path escapes catalog directory", code="path_not_allowed") from exc
    return resolved


def _repo_relative(path_value: str) -> str | None:
    raw = Path(path_value)
    try:
        resolved = raw.resolve() if raw.is_absolute() else (ROOT_DIR / raw).resolve()
        return resolved.relative_to(ROOT_DIR.resolve()).as_posix()
    except ValueError:
        return None


@lru_cache(maxsize=1)
def catalog_ids_by_path() -> dict[str, tuple[str, ...]]:
    mapping: dict[str, list[str]] = {}
    for relative in _CATALOG_FILES:
        path = _catalog_path(relative)
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload.get("evidence") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            evidence_id = str(row.get("id") or "")
            source = _repo_relative(str(row.get("path") or ""))
            if not evidence_id.startswith("EVD-IP-") or source is None:
                continue
            mapping.setdefault(source, [])
            if evidence_id not in mapping[source]:
                mapping[source].append(evidence_id)
    return {key: tuple(values) for key, values in mapping.items()}


def original_ids_for(source_path: str) -> tuple[str, ...]:
    relative = source_path.replace("\\", "/")
    if relative.startswith("/"):
        converted = _repo_relative(relative)
        relative = converted or relative
    return catalog_ids_by_path().get(relative, ())
