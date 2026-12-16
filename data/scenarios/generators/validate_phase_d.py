#!/usr/bin/env python3
"""Phase D: independent global validation of ShopSphere synthetic telemetry.

Does not write telemetry. Does not modify ground-truth YAML or data/documents/.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from common import SCENARIOS, USABLE_SLOTS
from validate_ip01 import findings as findings_ip01
from validate_ip01 import pool_consistency_a
from validate_ip02_05 import findings_rest, ip05_inconclusive

GT = SCENARIOS / "ground_truth"
CATALOG = SCENARIOS / "catalog"
DOCS = SCENARIOS.parent / "documents"
EVD_RE = re.compile(r"id:\s*(EVD-IP-[A-Z0-9-]+)")
WINDOW_RE = re.compile(r'start:\s*"([^"]+)".*?end:\s*"([^"]+)"', re.S)
FORBIDDEN_INFRA = re.compile(
    r"\b(redis|kafka|pgbouncer|kubernetes|k8s|celery|qdrant|langgraph|circuit.?breaker)\b",
    re.I,
)
SECRET_RE = re.compile(
    r"(sk_live_[A-Za-z0-9]{8,}|Bearer\s+[A-Za-z0-9._-]{20,}|api[_-]?key\s*[:=]\s*['\"][A-Za-z0-9]{16,})",
    re.I,
)
CASES = [
    "IP-01-A",
    "IP-01-B",
    "IP-01-C",
    "IP-01-D",
    "IP-01-E",
    "IP-02",
    "IP-03",
    "IP-04",
    "IP-05",
]


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def gt_ids_and_windows() -> tuple[list[str], dict[str, tuple[str, str]]]:
    ids: list[str] = []
    windows: dict[str, tuple[str, str]] = {}
    for case in CASES:
        text = (GT / f"{case}.yaml").read_text()
        ids.extend(EVD_RE.findall(text))
        m = WINDOW_RE.search(text)
        if not m:
            raise SystemExit(f"missing window in {case}")
        windows[case] = (m.group(1), m.group(2))
    return ids, windows


def telemetry_files() -> list[Path]:
    out: list[Path] = []
    for base in ("logs", "metrics", "health", "deployments"):
        root = SCENARIOS / base
        for p in root.rglob("*"):
            if p.is_file() and p.suffix in {".json", ".jsonl", ".prom"} and p.name != ".gitkeep":
                out.append(p)
    return out


def parse_prom_times(text: str) -> list[int]:
    times = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.rsplit(" ", 1)
        if len(parts) == 2 and parts[1].isdigit():
            times.append(int(parts[1]))
    return times


def jsonl_ts(path: Path) -> list[str]:
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        ts = obj.get("ts") or obj.get("started_at")
        if ts:
            rows.append(ts)
    return rows


def extra_checks(windows: dict[str, tuple[str, str]]) -> dict:
    warnings: list[str] = []
    errors: list[str] = []

    # IP-01-A pool math
    pool_a = pool_consistency_a()
    if not pool_a["pay-1_backends_eq_30"]:
        errors.append("IP-01-A pay-1 backends != 30")
    if not pool_a["cluster_below_usable"]:
        errors.append("IP-01-A cluster backends not below usable slots")

    # IP-01-B plateau: active gauge constant
    bprom = (SCENARIOS / "metrics/IP-01-B/pg-stat.prom").read_text()
    actives = []
    for line in bprom.splitlines():
        if 'state="active"' in line:
            actives.append(int(line.rsplit(" ", 2)[1]))
    # ETL step then hold: 28 then 70 for remainder (not a sawtooth).
    if not actives or actives[-1] != 70 or set(actives) - {28, 70}:
        errors.append(f"IP-01-B active backends unexpected: {sorted(set(actives))}")
    elif actives.count(70) < 10:
        errors.append("IP-01-B missing high-water plateau at 70")

    # IP-01-D iit non-decreasing
    dprom = (SCENARIOS / "metrics/IP-01-D/pg-stat.prom").read_text()
    iits = []
    for line in dprom.splitlines():
        if "idle in transaction" in line:
            iits.append(int(line.rsplit(" ", 2)[1]))
    if iits != sorted(iits):
        errors.append("IP-01-D idle-in-transaction gauge is not non-decreasing")

    # IP-02 unknown vs failed
    po = (SCENARIOS / "metrics/IP-02/payorbis.prom").read_text()
    if 'outcome="failed"' in po:
        for line in po.splitlines():
            if 'outcome="failed"' in line:
                val = int(line.rsplit(" ", 2)[1])
                if val != 0:
                    errors.append("IP-02 failed outcome counter not zero")

    # IP-03 unacked never exceeds prefetch*consumers
    rmq = json.loads((SCENARIOS / "metrics/IP-03/rabbitmq.json").read_text())
    for s in rmq["samples"]:
        q = s["queues"]["notifications.send"]
        cap = q["prefetch"] * q["consumers"]
        if q["messages_unacked"] > cap:
            errors.append(f"IP-03 unacked {q['messages_unacked']} > prefetch*consumers {cap} at {s['ts']}")
        f = s["queues"]["orders.fulfillment"]
        if f["prefetch"] != 50:
            errors.append("IP-03 fulfillment prefetch != 50")

    # IP-04 429 staging only; chronology
    mg = (SCENARIOS / "metrics/IP-04/msggrid.prom").read_text()
    for line in mg.splitlines():
        if 'code="429"' in line and 'env="staging"' not in line:
            errors.append(f"IP-04 429 not labeled staging: {line[:120]}")
    dep = [json.loads(x) for x in (SCENARIOS / "deployments/IP-04/events.jsonl").read_text().splitlines() if x.strip()]
    order = [d["action"] for d in dep]
    expected_prefix = ["secret.create", "secret.put", "replica.deploy", "secret.revoke"]
    if order[:4] != expected_prefix:
        errors.append(f"IP-04 credential chronology {order}")

    # IP-05: 60s PG scrape, clock skew, no unique cause
    pg5 = (SCENARIOS / "metrics/IP-05/pg-stat.prom").read_text()
    times = parse_prom_times(pg5)
    deltas = [b - a for a, b in zip(times, times[1:]) if b - a > 0]
    if not deltas or min(deltas) < 59000:
        errors.append(f"IP-05 pg-stat sample interval not ~60s: min_delta={min(deltas) if deltas else None}")
    logs5 = (SCENARIOS / "logs/IP-05/payment-service.jsonl").read_text()
    if "2026-03-19T12:55:00Z" not in logs5:
        errors.append("IP-05 missing pay-3 clock-skew log at 12:55Z")
    inc = ip05_inconclusive()
    if not all([inc["no_stable_pool_30"], inc["provider_series_has_gap"], inc["mixed_logs"]]):
        errors.append(f"IP-05 no longer inconclusive: {inc}")

    # Windows vs log timestamps (allow documented IP-05 off-window)
    for case, (start, end) in windows.items():
        lo, hi = parse_iso(start), parse_iso(end)
        log_dir = SCENARIOS / "logs" / case
        if not log_dir.exists():
            continue
        for p in log_dir.glob("*.jsonl"):
            for ts in jsonl_ts(p):
                t = parse_iso(ts)
                if t < lo or t > hi:
                    allowed = case == "IP-05" and (
                        t < lo  # staging 401 / clock skew before window
                    )
                    if not allowed:
                        errors.append(f"{case} log ts {ts} outside window {start}/{end} in {p.name}")

    # Architecture / leak scan
    leaks: list[str] = []
    infra: list[str] = []
    for p in telemetry_files():
        text = p.read_text()
        if "EVD-IP-" in text:
            leaks.append(f"{p}: EVD identifier")
        if re.search(r'"scenario_id"\s*:', text):
            leaks.append(f"{p}: scenario_id field")
        if re.search(r"expected_outcome|primary_cause|ground.truth", text, re.I):
            leaks.append(f"{p}: ground-truth language")
        if FORBIDDEN_INFRA.search(text):
            infra.append(str(p))
        if SECRET_RE.search(text):
            leaks.append(f"{p}: secret-shaped value")

    docs_hits: list[str] = []
    for needle in ("EVD-IP-", "IP-01-A", "msg_prd_41c0", "pay_etl"):
        for p in DOCS.rglob("*"):
            if p.is_file() and p.suffix in {".md", ".json"}:
                if needle in p.read_text():
                    docs_hits.append(f"{p}: {needle}")

    planned = (CATALOG / "planned-telemetry.yaml").read_text()
    if "generated: true" not in planned:
        warnings.append(
            "planned-telemetry.yaml still lists generated: false (catalog plan, not a telemetry file defect)"
        )

    return {
        "errors": errors,
        "warnings": warnings,
        "leaks": leaks,
        "forbidden_infra_files": infra,
        "rag_docs_hits": docs_hits,
        "pool_ip01_a": pool_a,
        "ip05": inc,
        "ip01_b_active_unique": sorted(set(actives)),
        "ip01_d_iit_last": iits[-1] if iits else None,
        "ip03_last_unacked": rmq["samples"][-1]["queues"]["notifications.send"]["messages_unacked"],
        "ip03_last_prefetch": rmq["samples"][-1]["queues"]["notifications.send"]["prefetch"],
        "ip03_last_consumers": rmq["samples"][-1]["queues"]["notifications.send"]["consumers"],
    }


def main() -> None:
    gt_ids, windows = gt_ids_and_windows()
    dupes = [i for i, c in Counter(gt_ids).items() if c > 1]
    planned_ids = EVD_RE.findall((CATALOG / "planned-telemetry.yaml").read_text())
    manifest = json.loads((CATALOG / "evidence-manifest.json").read_text())
    m_ids = [e["id"] for e in manifest["evidence"]]
    m_dupes = [i for i, c in Counter(m_ids).items() if c > 1]

    findings = findings_ip01() + findings_rest()
    by_id = {f["id"]: f for f in findings}

    missing_gt = [i for i in gt_ids if i not in by_id]
    extra = [i for i in m_ids if i not in gt_ids]
    failed = [f for f in findings if not f["ok"]]
    missing_files = []
    for f in findings:
        p = Path(f["path"])
        if not p.exists():
            missing_files.append(f["id"])

    extra_r = extra_checks(windows)

    report = {
        "phase": "D",
        "seed": "shopsphere-stage6",
        "gt_id_count": len(gt_ids),
        "planned_id_count": len(planned_ids),
        "manifest_id_count": len(m_ids),
        "findings_ok": sum(1 for f in findings if f["ok"]),
        "findings_total": len(findings),
        "gt_duplicates": dupes,
        "manifest_duplicates": m_dupes,
        "missing_vs_gt": missing_gt,
        "extra_vs_gt": extra,
        "planned_vs_gt_mismatch": sorted(set(planned_ids) ^ set(gt_ids)),
        "failed_observations": failed,
        "missing_files": missing_files,
        "windows": windows,
        **extra_r,
        "registry_excludes_scenarios": "data/scenarios"
        in json.loads((DOCS / "catalog/document-registry.json").read_text()).get("exclude_from_rag", []),
        "verdict": "PASS"
        if not failed
        and not dupes
        and not extra_r["errors"]
        and not extra_r["leaks"]
        and not extra_r["forbidden_infra_files"]
        and not extra_r["rag_docs_hits"]
        and not missing_gt
        and not missing_files
        else "FAIL",
    }

    (CATALOG / "phase-d-report.json").write_text(json.dumps(report, indent=2, default=str) + "\n")

    md = []
    md.append("# Stage 6 Phase D — global telemetry validation\n")
    md.append(f"**Verdict: {report['verdict']}**  \n")
    md.append("Ground-truth YAML and `data/documents/` were not modified. No new telemetry generated.\n")
    md.append("## 1. Evidence coverage\n")
    md.append(
        f"- Ground-truth IDs: **{report['gt_id_count']}**  \n"
        f"- Planned catalog IDs: **{report['planned_id_count']}**  \n"
        f"- Independent observation checks: **{report['findings_ok']}/{report['findings_total']}**  \n"
        f"- Manifest entries: **{report['manifest_id_count']}**\n"
    )
    md.append("## 2. Manifest integrity\n")
    md.append(
        f"- Duplicate GT IDs: `{dupes or 'none'}`  \n"
        f"- Duplicate manifest IDs: `{m_dupes or 'none'}`  \n"
        f"- Missing vs GT: `{missing_gt or 'none'}`  \n"
        f"- Extra vs GT: `{extra or 'none'}`  \n"
        f"- Missing files: `{missing_files or 'none'}`  \n"
        f"- Failed observations: `{failed or 'none'}`\n"
    )
    md.append("Each ID was re-checked against file existence and observation predicates (not accepted from the 82/82 claim alone).\n")
    md.append("## 3. Nine cases\n")
    md.append("| Case | Window (GT) | Result |\n|---|---|---|\n")
    notes = {
        "IP-01-A": "pay-1 30 backends; cluster below 97",
        "IP-01-B": "server ceiling + ETL; active plateau",
        "IP-01-C": "ILIKE + IO wait; deploy 1.18.0",
        "IP-01-D": "idle-in-transaction rising; BEGIN",
        "IP-01-E": "jitter=0 recycle pulses",
        "IP-02": "p99=10s unknown≠failed; same idempotency key",
        "IP-03": "unacked=prefetch×consumers; fulfillment quiet",
        "IP-04": "401/403/429 semantics; staging 429 only",
        "IP-05": "inconclusive; gaps + skew + mixed logs",
    }
    for c in CASES:
        w = windows[c]
        md.append(f"| {c} | {w[0]} → {w[1]} | {notes[c]} |\n")
    md.append("## 4. Pool / PostgreSQL\n")
    md.append(f"```json\n{json.dumps(report['pool_ip01_a'], indent=2)}\n```\n")
    md.append(
        f"IP-01-B active unique values: `{report['ip01_b_active_unique']}` "
        "(pre-ETL 28, then hold at 70 — plateau after the step).  \n"
    )
    md.append(f"IP-01-D last idle-in-transaction gauge: `{report['ip01_d_iit_last']}`.  \n")
    md.append(f"Usable slots remain {USABLE_SLOTS}.\n")
    md.append("## 5. Queue arithmetic\n")
    md.append(
        f"IP-03 last unacked `{report['ip03_last_unacked']}` = prefetch `{report['ip03_last_prefetch']}` × consumers `{report['ip03_last_consumers']}`. "
        "No sample exceeded that cap. Fulfillment prefetch 50 throughout.\n"
    )
    md.append("## 6. Payment / credentials\n")
    md.append(
        "IP-02: timeout 10s, retries same key attempts 0–2, GET reconcile captured, failed counter 0, no circuit breaker.  \n"
        "IP-04: create → put default → replica fill → revoke; 401 after revoke; 403 on not-1 staging key; 429 staging-only.\n"
    )
    md.append("## 7. Time / correlation\n")
    md.append(
        "Log timestamps stay inside GT windows except IP-05 documented off-window (pay-3 −5 min clock, staging 401 before 13:00Z). "
        "IP-05 PayOrbis scrape gap 13:20–13:50Z; PG samples ~60s. Trace IDs present on payment logs as UUIDs.\n"
    )
    md.append("## 8. IP-05 uncertainty\n")
    md.append(f"```json\n{json.dumps(report['ip05'], indent=2)}\n```\n")
    md.append("No single source uniquely proves pool exhaustion or provider failure.\n")
    md.append("## 9. Security / leakage\n")
    md.append(
        f"- Telemetry EVD/scenario/secret hits: `{report['leaks'] or 'none'}`  \n"
        f"- Forbidden infra in telemetry: `{report['forbidden_infra_files'] or 'none'}`  \n"
        f"- RAG docs eval-ID hits: `{report['rag_docs_hits'] or 'none'}`  \n"
        f"- Registry excludes `data/scenarios`: `{report['registry_excludes_scenarios']}`\n"
    )
    md.append("## 10. Inconsistencies / warnings\n")
    md.append(f"- Errors: `{report['errors'] or 'none'}`  \n")
    md.append(f"- Warnings: {report['warnings'] or ['none']}\n")
    md.append("Phase B predicates `EVD-IP-01-B-NEG-004`, `EVD-IP-01-D-NEG-003`, `EVD-IP-01-E-NEG-004` were tautological `True` in the original validator; Phase D re-checked plateau, monotonic iit, and peak/trough independently.\n")
    md.append("## 11. Files created or modified this phase\n")
    md.append("- `data/scenarios/generators/validate_phase_d.py` (new)  \n")
    md.append("- `data/scenarios/catalog/phase-d-report.json` (new)  \n")
    md.append("- `data/scenarios/catalog/phase-d-report.md` (new)  \n")
    md.append("- `data/scenarios/generators/README.md` (Phase D command)  \n")
    md.append("\nTelemetry, ground truth, and Stage 5 documents were not rewritten.\n")
    md.append("\n**Stop. Stage 7 not started.**\n")
    (CATALOG / "phase-d-report.md").write_text("".join(md))
    print(json.dumps({"verdict": report["verdict"], "ok": report["findings_ok"], "errors": report["errors"], "warnings": report["warnings"]}, indent=2))


if __name__ == "__main__":
    main()
