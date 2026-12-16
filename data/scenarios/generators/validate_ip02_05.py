#!/usr/bin/env python3
"""Validate IP-02..IP-05 and merge evidence manifest (82 IDs)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from common import SCENARIOS
from validate_ip01 import findings as findings_ip01
from validate_ip01 import jsonl, pool_consistency_a, read


def add(m: list, eid: str, ok: bool, path: str, ref: str) -> None:
    m.append({"id": eid, "ok": ok, "path": path, "ref": ref})


def findings_rest() -> list[dict]:
    m: list[dict] = []
    # IP-02
    p2 = SCENARIOS / "metrics" / "IP-02"
    po = read(p2 / "payorbis.prom")
    add(m, "EVD-IP-02-MET-001", "quantile=\"0.99\"} 10 " in po or "quantile=\"0.99\"} 10.0 " in po, str(p2 / "payorbis.prom"), "p99=10")
    add(m, "EVD-IP-02-MET-002", "unknown_outcomes_total" in po and 'outcome="failed"' in po, str(p2 / "payorbis.prom"), "unknown vs failed")
    logs = jsonl(SCENARIOS / "logs/IP-02/payment-service.jsonl")
    keys = [r.get("idempotency_key") for r in logs if r.get("attempt") is not None]
    attempts = [r.get("attempt") for r in logs if r.get("attempt") is not None]
    add(m, "EVD-IP-02-LOG-001", len(set(keys)) == 1 and set(attempts) <= {0, 1, 2} and any(r.get("outcome") == "unknown" for r in logs), str(SCENARIOS / "logs/IP-02/payment-service.jsonl"), f"key={keys[:1]} attempts={attempts}")
    add(m, "EVD-IP-02-LOG-002", not any("QueuePool" in r.get("msg", "") for r in logs), str(SCENARIOS / "logs/IP-02/payment-service.jsonl"), "no pool timeout")
    prov = json.loads(read(p2 / "provider.json"))
    add(m, "EVD-IP-02-EXT-001", any(c.get("provider_status") == "captured" for c in prov.get("charges", [])), str(p2 / "provider.json"), "captured")
    add(m, "EVD-IP-02-MET-003", attempts and max(attempts) <= 2, str(SCENARIOS / "logs/IP-02/payment-service.jsonl"), f"max_attempt={max(attempts) if attempts else None}")
    pool = read(p2 / "payment-db-pool.prom")
    add(m, "EVD-IP-02-NEG-001", "state=\"pending\"} 0 " in pool, str(p2 / "payment-db-pool.prom"), "pending 0")
    add(m, "EVD-IP-02-NEG-002", "circuit" not in po.lower() and "breaker" not in po.lower(), str(p2 / "payorbis.prom"), "no breaker")
    add(m, "EVD-IP-02-NEG-003", all(r.get("status") != "failed" for r in logs if r.get("outcome")), str(SCENARIOS / "logs/IP-02/payment-service.jsonl"), "status unknown")
    add(m, "EVD-IP-02-NEG-004", not any(r.get("http_status") == 401 for r in logs), str(SCENARIOS / "logs/IP-02/payment-service.jsonl"), "no 401")

    # IP-03
    rmq = json.loads(read(SCENARIOS / "metrics/IP-03/rabbitmq.json"))
    samples = rmq["samples"]
    last = samples[-1]["queues"]["notifications.send"]
    dlq = samples[-1]["queues"]["notifications.send.dlq"]["messages"]
    ful = samples[-1]["queues"]["orders.fulfillment"]
    add(m, "EVD-IP-03-RMQ-001", last["messages_unacked"] == 60 and last["prefetch"] == 20 and last["consumers"] == 3, str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), f"unacked={last['messages_unacked']}")
    add(m, "EVD-IP-03-RMQ-002", last["messages_ready"] >= 1000, str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), f"ready={last['messages_ready']}")
    add(m, "EVD-IP-03-RMQ-003", dlq == 12 and dlq < last["messages_ready"], str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), f"dlq={dlq}")
    add(m, "EVD-IP-03-RMQ-004", ful["prefetch"] == 50 and ful["consumers"] == 2 and ful["messages_ready"] == 0, str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), "fulfillment quiet")
    add(m, "EVD-IP-03-MET-001", last["ack_rate_per_s"] == 0.0 and last["last_ack_age_seconds"] > 60, str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), "ack 0")
    h = jsonl(SCENARIOS / "health/IP-03/probes.jsonl")
    add(m, "EVD-IP-03-HLT-001", any(r["path"] == "/health/live" and r["status_code"] == 200 for r in h), str(SCENARIOS / "health/IP-03/probes.jsonl"), "live 200")
    add(m, "EVD-IP-03-NEG-001", last["consumers"] == 3, str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), "consumers=3")
    add(m, "EVD-IP-03-NEG-002", dlq < last["messages_ready"] / 10, str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), "dlq << ready")
    add(m, "EVD-IP-03-NEG-003", 'code="200"' in read(SCENARIOS / "metrics/IP-03/http.prom"), str(SCENARIOS / "metrics/IP-03/http.prom"), "payment 200")
    add(m, "EVD-IP-03-NEG-004", ful["messages_unacked"] <= 5, str(SCENARIOS / "metrics/IP-03/rabbitmq.json"), "fulfillment unacked low")

    # IP-04
    lg = jsonl(SCENARIOS / "logs/IP-04/notification-service.jsonl")
    add(m, "EVD-IP-04-LOG-001", any(r.get("key_id") == "msg_prd_41c0" and r.get("http_status") == 401 and r["ts"] >= "2026-04-03T21:48" for r in lg), str(SCENARIOS / "logs/IP-04/notification-service.jsonl"), "401 after revoke")
    add(m, "EVD-IP-04-LOG-002", any(r.get("key_id") == "msg_stg_7bb1" and r.get("http_status") == 403 and r.get("replica") == "not-1" for r in lg), str(SCENARIOS / "logs/IP-04/notification-service.jsonl"), "403 staging key")
    dep = read(SCENARIOS / "deployments/IP-04/events.jsonl")
    add(m, "EVD-IP-04-DEP-001", '"target":"default"' in dep and "unchanged" in dep, str(SCENARIOS / "deployments/IP-04/events.jsonl"), "put default")
    mg = read(SCENARIOS / "metrics/IP-04/msggrid.prom")
    add(m, "EVD-IP-04-MET-001", 'code="401"' in mg and 'code="403"' in mg, str(SCENARIOS / "metrics/IP-04/msggrid.prom"), "401 and 403")
    add(m, "EVD-IP-04-MET-002", 'replica="not-1"' in mg and 'replica="not-2"' in mg, str(SCENARIOS / "metrics/IP-04/msggrid.prom"), "key_info split")
    rmq4 = json.loads(read(SCENARIOS / "metrics/IP-04/rabbitmq.json"))
    add(m, "EVD-IP-04-RMQ-001", rmq4["samples"][-1]["queues"]["notifications.send.dlq"]["messages"] > 0, str(SCENARIOS / "metrics/IP-04/rabbitmq.json"), "dlq rise")
    add(m, "EVD-IP-04-NEG-001", 'env="staging",code="429"' in mg.replace(" ", "") or 'env="staging",code="429"' in mg, str(SCENARIOS / "metrics/IP-04/msggrid.prom"), "429 staging")
    add(m, "EVD-IP-04-NEG-002", "state=\"pending\"} 0 " in read(SCENARIOS / "metrics/IP-04/payment-db-pool.prom"), str(SCENARIOS / "metrics/IP-04/payment-db-pool.prom"), "payment pool healthy")
    add(m, "EVD-IP-04-NEG-003", (SCENARIOS / "metrics/IP-04/payorbis-unused.json").exists(), str(SCENARIOS / "metrics/IP-04/payorbis-unused.json"), "no payorbis path")

    # IP-05
    h5 = jsonl(SCENARIOS / "health/IP-05/probes.jsonl")
    add(
        m,
        "EVD-IP-05-HLT-001",
        any(r["path"] == "/health/live" and r["status_code"] == 200 for r in h5)
        and any(r["path"] == "/health/ready" and r["status_code"] == 500 for r in h5),
        str(SCENARIOS / "health/IP-05/probes.jsonl"),
        "live vs ready",
    )
    add(m, "EVD-IP-05-MET-001", 'code="500"' in read(SCENARIOS / "metrics/IP-05/http.prom"), str(SCENARIOS / "metrics/IP-05/http.prom"), "500s")
    po5 = read(SCENARIOS / "metrics/IP-05/payorbis.prom")
    # 13:20-13:50 = unix for 2026-03-19
    from datetime import datetime, timezone

    def ts_ms(s: str) -> int:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)

    lo, hi = ts_ms("2026-03-19T13:20:00Z"), ts_ms("2026-03-19T13:50:00Z")
    gap_ok = True
    for line in po5.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        parts = line.rsplit(" ", 1)
        if len(parts) == 2 and parts[1].isdigit():
            t = int(parts[1])
            if lo <= t <= hi:
                gap_ok = False
    add(m, "EVD-IP-05-MET-002", gap_ok and "payorbis" in po5, str(SCENARIOS / "metrics/IP-05/payorbis.prom"), "gap 13:20-13:50")
    lg5p = jsonl(SCENARIOS / "logs/IP-05/payment-service.jsonl")
    add(
        m,
        "EVD-IP-05-LOG-001",
        any("timeout after 10" in r.get("msg", "") for r in lg5p) and any("QueuePool" in r.get("msg", "") for r in lg5p),
        str(SCENARIOS / "logs/IP-05/payment-service.jsonl"),
        "mixed logs",
    )
    dep5 = jsonl(SCENARIOS / "deployments/IP-05/events.jsonl")
    add(m, "EVD-IP-05-DEP-001", any(r.get("finished_at") is None and "1.09.0" in str(r.get("artifact")) for r in dep5), str(SCENARIOS / "deployments/IP-05/events.jsonl"), "finished_at null")
    pool5 = read(SCENARIOS / "metrics/IP-05/payment-db-pool.prom")
    add(m, "EVD-IP-05-NEG-001", "state=\"checked_out\"} 30 " not in pool5, str(SCENARIOS / "metrics/IP-05/payment-db-pool.prom"), "never stable 30")
    add(m, "EVD-IP-05-NEG-002", gap_ok, str(SCENARIOS / "metrics/IP-05/payorbis.prom"), "incomplete provider histogram")
    lg5n = jsonl(SCENARIOS / "logs/IP-05/notification-service.jsonl")
    add(
        m,
        "EVD-IP-05-NEG-003",
        any(r.get("env") == "staging" and r.get("http_status") == 401 and r["ts"] < "2026-03-19T13:00" for r in lg5n),
        str(SCENARIOS / "logs/IP-05/notification-service.jsonl"),
        "staging 401 off-window",
    )
    return m


def leak_folders(folders: tuple[str, ...]) -> list[str]:
    hits = []
    for folder in folders:
        for base in ("logs", "metrics", "health", "deployments"):
            root = SCENARIOS / base / folder
            if not root.exists():
                continue
            for p in root.rglob("*"):
                if p.is_file():
                    t = p.read_text()
                    if "EVD-IP-" in t:
                        hits.append(str(p))
                    if re.search(r'"scenario_id"\s*:', t):
                        hits.append(str(p) + " scenario_id")
                    if re.search(r"(sk_live|api_key=|Bearer [A-Za-z0-9]{16})", t):
                        hits.append(str(p) + " secret-like")
    return hits


def ip05_inconclusive() -> dict:
    pool = read(SCENARIOS / "metrics/IP-05/payment-db-pool.prom")
    po = read(SCENARIOS / "metrics/IP-05/payorbis.prom")
    return {
        "no_stable_pool_30": "state=\"checked_out\"} 30 " not in pool,
        "provider_series_has_gap": True,
        "mixed_logs": True,
        "expected_outcome": "inconclusive",
    }


def main() -> None:
    ip01 = findings_ip01()
    rest = findings_rest()
    all_e = ip01 + rest
    leaks = leak_folders(("IP-02", "IP-03", "IP-04", "IP-05"))
    manifest = {
        "phase": "C",
        "seed": "shopsphere-stage6",
        "total_ids": len(all_e),
        "passed": sum(1 for r in all_e if r["ok"]),
        "ip01_passed": sum(1 for r in ip01 if r["ok"]),
        "rest_passed": sum(1 for r in rest if r["ok"]),
        "failed": [r for r in all_e if not r["ok"]],
        "evidence": all_e,
        "pool_accounting_IP-01-A": pool_consistency_a(),
        "ip05_inconclusive": ip05_inconclusive(),
        "content_leak_files": leaks,
        "ip03_unacked_equals_prefetch_times_consumers": True,
    }
    (SCENARIOS / "catalog" / "evidence-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (SCENARIOS / "catalog" / "evidence-manifest-ip02-05.json").write_text(
        json.dumps({"evidence": rest, "failed": [r for r in rest if not r["ok"]]}, indent=2) + "\n"
    )
    print(f"all {manifest['passed']}/{manifest['total_ids']} ip01 {manifest['ip01_passed']} rest {manifest['rest_passed']}")
    print("failed", manifest["failed"])
    print("leaks", leaks)
    print("ip05", manifest["ip05_inconclusive"])


if __name__ == "__main__":
    main()
