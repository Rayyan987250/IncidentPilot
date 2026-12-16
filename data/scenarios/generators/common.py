"""Shared helpers for ShopSphere synthetic telemetry. Stdlib only."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

# generators/ -> scenarios/ -> data/ -> repo
ROOT = Path(__file__).resolve().parents[3]
SCENARIOS = ROOT / "data" / "scenarios"
SEED = "shopsphere-stage6"

POOL_SIZE = 20
MAX_OVERFLOW = 10
MAX_CHECKOUTS = POOL_SIZE + MAX_OVERFLOW  # 30 per replica
MAX_CONNECTIONS = 100
SUPERUSER_RESERVED = 3
USABLE_SLOTS = MAX_CONNECTIONS - SUPERUSER_RESERVED  # 97
REPLICAS = ("pay-1", "pay-2", "pay-3", "pay-4")
SCRAPE = timedelta(seconds=15)


def rng() -> random.Random:
    return random.Random(SEED)


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def scrapes(start: datetime, end: datetime) -> list[datetime]:
    out: list[datetime] = []
    t = start
    while t <= end:
        out.append(t)
        t += SCRAPE
    return out


def ms(ts: datetime) -> int:
    return int(ts.timestamp() * 1000)


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))


def metric_line(name: str, labels: dict[str, str], value: float, ts: datetime) -> str:
    lab = ",".join(f'{k}="{v}"' for k, v in labels.items())
    v = int(value) if float(value).is_integer() else round(value, 4)
    return f"{name}{{{lab}}} {v} {ms(ts)}"
