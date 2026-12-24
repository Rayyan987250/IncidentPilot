"""Write evaluation reports as JSON and Markdown. No invented scores."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.config import ROOT_DIR

REPORT_DIR = Path("docs/evaluation/reports")


def report_paths(stem: str) -> tuple[Path, Path]:
    base = ROOT_DIR / REPORT_DIR
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{stem}.json", base / f"{stem}.md"


def write_report(stem: str, payload: dict[str, Any]) -> tuple[Path, Path]:
    json_path, md_path = report_paths(stem)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_to_markdown(payload), encoding="utf-8")
    return json_path, md_path


def _to_markdown(payload: dict[str, Any]) -> str:
    kind = payload.get("kind", "evaluation")
    lines = [
        f"# {kind} evaluation",
        "",
        f"- Dataset: `{payload.get('dataset_version', '')}`",
        f"- Quality threshold: `{payload.get('quality_threshold')}` (none by design)",
        "",
        str(payload.get("note") or ""),
        "",
    ]
    index = payload.get("index") or {}
    if index:
        lines.append("## Index")
        for key, value in index.items():
            lines.append(f"- {key}: `{value}`")
        lines.append("")
    config = payload.get("config") or {}
    if config:
        lines.append("## Configuration")
        for key, value in config.items():
            lines.append(f"- {key}: `{value}`")
        lines.append("")
    aggregate = payload.get("aggregate") or {}
    if aggregate:
        lines.append("## Aggregate metrics")
        for stage, metrics in aggregate.items():
            if not isinstance(metrics, dict):
                lines.append(f"- {stage}: `{metrics}`")
                continue
            lines.append(f"### {stage}")
            for key, value in metrics.items():
                lines.append(f"- {key}: `{value}`")
            lines.append("")
    cases = payload.get("cases") or []
    if cases and payload.get("kind") == "investigation":
        lines.append("## Cases")
        for case in cases:
            if not isinstance(case, dict):
                continue
            lines.append(
                f"- `{case.get('id')}`: outcome `{case.get('actual_outcome')}` "
                f"(expected `{case.get('expected_outcome')}`, "
                f"aligned `{case.get('outcome_aligned')}`, "
                f"tool_recall `{case.get('tool_recall')}`, "
                f"hard_fails `{case.get('hard_fails')}`)"
            )
        lines.append("")
    failed = payload.get("failed_tests") or []
    lines.append("## Failed cases")
    if not failed:
        lines.append("None.")
    else:
        for item in failed:
            lines.append(f"- `{item}`")
    lines.append("")
    ragas = payload.get("ragas")
    if ragas:
        lines.append("## RAGAS")
        lines.append(f"- status: `{ragas.get('status')}`")
        if ragas.get("reason"):
            lines.append(f"- reason: `{ragas.get('reason')}`")
        lines.append("")
    return "\n".join(lines) + "\n"
