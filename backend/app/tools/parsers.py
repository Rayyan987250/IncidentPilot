"""Parse synthetic telemetry. Read-only. No SQL or shell."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from app.investigation.timewindow import as_utc, from_epoch_ms, parse_iso_utc

_PROM = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)\{([^}]*)\}\s+([^\s]+)(?:\s+(\d+))?$"
)
_LABEL = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="([^"]*)"')


def parse_iso(value: str | None) -> datetime | None:
    return parse_iso_utc(value)


def in_window(
    ts: datetime | None,
    start: datetime | None,
    end: datetime | None,
) -> bool:
    if ts is None:
        return True
    utc_ts, _ = as_utc(ts, field="timestamp")
    utc_start, _ = as_utc(start, field="time_window_start")
    utc_end, _ = as_utc(end, field="time_window_end")
    if utc_ts is None:
        return True
    if utc_start is not None and utc_ts < utc_start:
        return False
    if utc_end is not None and utc_ts > utc_end:
        return False
    return True


def parse_prom(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        match = _PROM.match(line.strip())
        if not match:
            continue
        labels = {k: v for k, v in _LABEL.findall(match.group(2))}
        try:
            value = float(match.group(3))
        except ValueError:
            continue
        ts_ms = int(match.group(4)) if match.group(4) else None
        rows.append(
            {
                "metric": match.group(1),
                "labels": labels,
                "value": value,
                "ts_ms": ts_ms,
            }
        )
    return rows


def latest_prom_by_identity(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    latest: dict[tuple[Any, ...], dict[str, Any]] = {}
    for row in rows:
        key = (row["metric"], tuple(sorted(row["labels"].items())))
        prev = latest.get(key)
        if prev is None or (row["ts_ms"] or 0) >= (prev["ts_ms"] or 0):
            latest[key] = row
    return list(latest.values())


def summarize_prom_series(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for row in rows:
        key = (row["metric"], tuple(sorted(row["labels"].items())))
        grouped.setdefault(key, []).append(row)
    summaries: list[dict[str, Any]] = []
    for key, series in grouped.items():
        ordered = sorted(series, key=lambda item: item.get("ts_ms") or 0)
        values = [float(item["value"]) for item in ordered]
        first = ordered[0]
        last = ordered[-1]
        summaries.append(
            {
                "metric": first["metric"],
                "labels": first["labels"],
                "sample_count": len(ordered),
                "first": first["value"],
                "last": last["value"],
                "min": min(values),
                "max": max(values),
                "avg": round(sum(values) / len(values), 4),
                "delta": last["value"] - first["value"],
                "first_ts_ms": first.get("ts_ms"),
                "last_ts_ms": last.get("ts_ms"),
                "sustained_nonzero": all(value > 0 for value in values) and len(values) > 1,
                "spike": max(values) > (sum(values) / len(values)) * 2 if values else False,
            }
        )
        _ = key
    return summaries


def filter_prom_window(
    rows: list[dict[str, Any]],
    start: datetime | None,
    end: datetime | None,
) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for row in rows:
        ts = from_epoch_ms(row.get("ts_ms"))
        if in_window(ts, start, end):
            kept.append(row)
    return kept


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if isinstance(item, dict):
            rows.append(item)
    return rows
