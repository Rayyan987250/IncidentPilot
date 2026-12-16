#!/usr/bin/env python3
"""Generate IP-01-A..E telemetry. Seed shopsphere-stage6. No scenario IDs in records."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from common import (
    MAX_CHECKOUTS,
    MAX_OVERFLOW,
    POOL_SIZE,
    REPLICAS,
    SCENARIOS,
    USABLE_SLOTS,
    iso,
    metric_line,
    parse_ts,
    rng,
    scrapes,
    write_json,
    write_jsonl,
    write_text,
)

R = rng()


def trace() -> str:
    return str(uuid.UUID(int=R.getrandbits(128), version=4))


def header(names: list[tuple[str, str]]) -> str:
    lines = []
    for n, t in names:
        lines.append(f"# TYPE {n} {t}")
    return "\n".join(lines) + "\n"


def emit_pool(
    lines: list[str],
    ts: datetime,
    replica: str,
    idle: int,
    checked_out: int,
    overflow: int,
    pending: int,
    timeouts: int,
) -> None:
    svc = {"service": "payment-service", "replica": replica, "env": "production"}
    for state, val in (
        ("idle", idle),
        ("checked_out", checked_out),
        ("overflow", overflow),
        ("pending", pending),
    ):
        lines.append(
            metric_line("shopsphere_db_pool_connections", {**svc, "state": state}, val, ts)
        )
    lines.append(
        metric_line(
            "shopsphere_db_pool_acquire_timeouts_total",
            {"service": "payment-service", "replica": replica, "env": "production"},
            timeouts,
            ts,
        )
    )


def emit_http(lines: list[str], ts: datetime, replica: str, code: str, n: int, dur: float, result: str) -> None:
    lines.append(
        metric_line(
            "shopsphere_http_requests_total",
            {
                "service": "payment-service",
                "replica": replica,
                "route": "POST /v1/payments",
                "code": code,
                "env": "production",
            },
            n,
            ts,
        )
    )
    lines.append(
        metric_line(
            "shopsphere_http_request_duration_seconds",
            {
                "service": "payment-service",
                "replica": replica,
                "route": "POST /v1/payments",
                "result": result,
                "env": "production",
            },
            dur,
            ts,
        )
    )


def emit_payorbis(lines: list[str], ts: datetime, p99: float, unknown: int, ok: int) -> None:
    lines.append(
        metric_line(
            "shopsphere_payorbis_request_duration_seconds",
            {"service": "payment-service", "env": "production", "quantile": "0.99"},
            p99,
            ts,
        )
    )
    lines.append(
        metric_line(
            "shopsphere_payorbis_unknown_outcomes_total",
            {"service": "payment-service", "env": "production"},
            unknown,
            ts,
        )
    )
    lines.append(
        metric_line(
            "shopsphere_payorbis_requests_total",
            {"service": "payment-service", "env": "production", "outcome": "succeeded"},
            ok,
            ts,
        )
    )


def emit_pg_gauge(lines: list[str], ts: datetime, by_state: dict[str, int]) -> None:
    for state, n in by_state.items():
        lines.append(
            metric_line(
                "shopsphere_pg_stat_activity",
                {"datname": "payments", "state": state},
                n,
                ts,
            )
        )


def pg_row(
    pid: int,
    app: str,
    state: str,
    query: str,
    ts: datetime,
    age_s: int,
    wait: str | None = None,
) -> dict:
    start = ts - timedelta(seconds=age_s)
    return {
        "pid": pid,
        "datname": "payments",
        "usename": "pay_app",
        "application_name": app,
        "backend_type": "client backend",
        "state": state,
        "wait_event_type": wait,
        "wait_event": "DataFileRead" if wait == "IO" else wait,
        "query": query,
        "query_start": iso(start),
        "state_change": iso(start),
        "backend_start": iso(start - timedelta(minutes=5)),
    }


def health_row(ts: datetime, replica: str, path: str, code: int) -> dict:
    return {
        "ts": iso(ts),
        "service": "payment-service",
        "env": "production",
        "replica": replica,
        "path": path,
        "status_code": code,
    }


def log_row(
    ts: datetime,
    replica: str,
    level: str,
    msg: str,
    extra: dict | None = None,
) -> dict:
    row = {
        "ts": iso(ts),
        "service": "payment-service",
        "env": "production",
        "replica": replica,
        "level": level,
        "msg": msg,
        "trace_id": trace(),
    }
    if extra:
        row.update(extra)
    return row


def write_prom(folder: str, name: str, type_pairs: list[tuple[str, str]], body: list[str]) -> None:
    path = SCENARIOS / "metrics" / folder / name
    write_text(path, header(type_pairs) + "\n".join(body) + "\n")


# --- IP-01-A: pay-1 pool full; cluster PG ~50 ---
def gen_a() -> None:
    start, end = parse_ts("2026-11-04T14:02:00Z"), parse_ts("2026-11-04T14:47:00Z")
    times = scrapes(start, end)
    pool_l: list[str] = []
    http_l: list[str] = []
    pg_l: list[str] = []
    po_l: list[str] = []
    logs: list[dict] = []
    health: list[dict] = []
    timeouts = {r: 0 for r in REPLICAS}
    ok_po = 0
    pid = 1000
    snapshot_rows: list[dict] = []
    mid = times[len(times) // 2]

    # Steady per-replica backends: pay-1 = 30, others ~6–8
    others = {"pay-2": (2, 5, 0, 0), "pay-3": (3, 4, 0, 0), "pay-4": (4, 3, 0, 0)}

    for i, ts in enumerate(times):
        # pay-1 saturated after a few minutes
        hot = ts >= start + timedelta(minutes=3)
        if hot:
            a_idle, a_co, a_ov, a_pend = 0, POOL_SIZE, MAX_OVERFLOW, 8 + (i % 5)
            timeouts["pay-1"] += 2
        else:
            a_idle, a_co, a_ov, a_pend = 8, 6, 0, 0
        emit_pool(pool_l, ts, "pay-1", a_idle, a_co, a_ov, a_pend, timeouts["pay-1"])
        emit_http(
            http_l,
            ts,
            "pay-1",
            "503" if hot else "200",
            12 if hot else 8,
            30.1 if hot else 0.12,
            "error" if hot else "success",
        )
        for rep, (idle, co, ov, pend) in others.items():
            emit_pool(pool_l, ts, rep, idle, co, ov, pend, 0)
            emit_http(http_l, ts, rep, "200", 6, 0.11, "success")
        backends = {
            "idle": (8 if not hot else 0) + 2 + 3 + 4,
            "active": (6 if not hot else 20) + 5 + 4 + 3,
            "idle in transaction": 1,
        }
        # When hot, pay-1 contributes 20 active-ish + 10 idle checked (still idle or active short)
        if hot:
            backends = {"idle": 2 + 3 + 4 + 10, "active": 20 + 5 + 4 + 3, "idle in transaction": 1}
        emit_pg_gauge(pg_l, ts, backends)
        ok_po += 10
        emit_payorbis(po_l, ts, 0.28 + R.random() * 0.05, 0, ok_po)

        for r in REPLICAS:
            health.append(health_row(ts, r, "/health/live", 200))
            ready = 503 if (hot and r == "pay-1") else 200
            health.append(health_row(ts, r, "/health/ready", ready))
            health.append(health_row(ts, r, "/health", 200))

        if hot and i % 4 == 0:
            logs.append(
                log_row(
                    ts,
                    "pay-1",
                    "error",
                    "QueuePool limit of size 20 overflow 10 reached, connection timed out, timeout 30.00",
                    {"pool_checked_out": 20, "pool_overflow": 10, "pool_pending": a_pend},
                )
            )
        if ts == mid:
            # ~51 backends: 30 pay-1 + 7+7+7
            for n in range(20):
                snapshot_rows.append(
                    pg_row(pid, "pay-1", "active", "SELECT 1", ts, 1)
                )
                pid += 1
            for n in range(10):
                snapshot_rows.append(pg_row(pid, "pay-1", "idle", "COMMIT", ts, 2))
                pid += 1
            for app, n, st in (("pay-2", 7, "idle"), ("pay-3", 7, "idle"), ("pay-4", 7, "active")):
                for _ in range(n):
                    snapshot_rows.append(pg_row(pid, app, st, "SELECT amount_cents FROM payment_intents WHERE id = $1", ts, 1))
                    pid += 1
            snapshot_rows.append(
                pg_row(pid, "pay-2", "idle in transaction", "BEGIN", ts, 20)
            )

    folder = "IP-01-A"
    write_prom(
        folder,
        "payment-db-pool.prom",
        [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")],
        pool_l,
    )
    write_prom(folder, "http.prom", [("shopsphere_http_requests_total", "counter"), ("shopsphere_http_request_duration_seconds", "gauge")], http_l)
    write_prom(folder, "pg-stat.prom", [("shopsphere_pg_stat_activity", "gauge")], pg_l)
    write_prom(
        folder,
        "payorbis.prom",
        [
            ("shopsphere_payorbis_request_duration_seconds", "gauge"),
            ("shopsphere_payorbis_unknown_outcomes_total", "counter"),
            ("shopsphere_payorbis_requests_total", "counter"),
        ],
        po_l,
    )
    write_json(SCENARIOS / "metrics" / folder / "pg-stat-activity.json", {"captured_at": iso(mid), "rows": snapshot_rows})
    write_jsonl(SCENARIOS / "logs" / folder / "payment-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)
    write_json(
        SCENARIOS / "metrics" / folder / "pool-accounting.json",
        {
            "note": "pay-1 idle+checked_out+overflow == backends for that app_name; pending is not a backend",
            "pool_size": POOL_SIZE,
            "max_overflow": MAX_OVERFLOW,
            "max_checkouts_per_replica": MAX_CHECKOUTS,
            "usable_server_slots": USABLE_SLOTS,
            "snapshot_backend_count": len(snapshot_rows),
        },
    )


def gen_b() -> None:
    start, end = parse_ts("2026-09-18T09:10:00Z"), parse_ts("2026-09-18T09:41:00Z")
    times = scrapes(start, end)
    pool_l, http_l, pg_l, po_l = [], [], [], []
    logs, health = [], []
    timeouts = {r: 0 for r in REPLICAS}
    ok_po = 0
    mid = times[len(times) // 2]
    rows: list[dict] = []
    pid = 2000
    for i, ts in enumerate(times):
        hot = ts >= start + timedelta(minutes=4)
        web_each = 15 if hot else 10
        etl = 40 if hot else 8
        for r in REPLICAS:
            idle, co, ov = 2, min(web_each, 15), max(0, web_each - 15)
            if hot:
                timeouts[r] += 1
                emit_pool(pool_l, ts, r, 0, 15, 0, 20, timeouts[r])
                emit_http(http_l, ts, r, "503", 9, 5.0, "error")
            else:
                emit_pool(pool_l, ts, r, idle, co, ov, 0, 0)
                emit_http(http_l, ts, r, "200", 7, 0.1, "success")
            health.append(health_row(ts, r, "/health/live", 200))
            health.append(health_row(ts, r, "/health/ready", 503 if hot else 200))
        total_web = 4 * (15 if hot else 10)
        emit_pg_gauge(
            pg_l,
            ts,
            {
                "idle": total_web // 2,
                "active": total_web - total_web // 2 + (etl if hot else etl),
                "idle in transaction": 1,
            },
        )
        ok_po += 8
        emit_payorbis(po_l, ts, 0.22, 0, ok_po)
        if hot and i % 5 == 0:
            logs.append(
                log_row(
                    ts,
                    "pay-2",
                    "error",
                    "FATAL: remaining connection slots are reserved for superuser connections",
                    {"sqlstate": "53300"},
                )
            )
        if ts == mid and hot:
            for r in REPLICAS:
                for _ in range(15):
                    rows.append(pg_row(pid, r, "idle", "SELECT 1", ts, 2))
                    pid += 1
            for _ in range(37):
                rows.append(pg_row(pid, "pay_etl", "active", "COPY payment_intents FROM STDIN", ts, 4))
                pid += 1
            # 4*15+37 = 97
    folder = "IP-01-B"
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
    write_prom(folder, "http.prom", [("shopsphere_http_requests_total", "counter"), ("shopsphere_http_request_duration_seconds", "gauge")], http_l)
    write_prom(folder, "pg-stat.prom", [("shopsphere_pg_stat_activity", "gauge")], pg_l)
    write_prom(folder, "payorbis.prom", [("shopsphere_payorbis_request_duration_seconds", "gauge"), ("shopsphere_payorbis_unknown_outcomes_total", "counter"), ("shopsphere_payorbis_requests_total", "counter")], po_l)
    write_json(SCENARIOS / "metrics" / folder / "pg-stat-activity.json", {"captured_at": iso(mid), "rows": rows})
    write_jsonl(SCENARIOS / "logs" / folder / "payment-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)


def gen_c() -> None:
    start, end = parse_ts("2026-10-02T19:00:00Z"), parse_ts("2026-10-02T19:35:00Z")
    times = scrapes(start, end)
    pool_l, http_l, pg_l, po_l = [], [], [], []
    logs, health, deploys = [], [], []
    deploys.append(
        {
            "ts": iso(start),
            "service": "payment-service",
            "env": "production",
            "artifact": "payment-service:1.18.0",
            "started_at": iso(start),
            "finished_at": iso(start + timedelta(minutes=3)),
            "change": "add GET /v1/payments search filter",
        }
    )
    timeouts = {r: 0 for r in REPLICAS}
    ok_po = 0
    mid = times[len(times) // 2]
    rows: list[dict] = []
    pid = 3000
    q = "SELECT * FROM payment_intents WHERE customer_email ILIKE $1"
    for i, ts in enumerate(times):
        hot = ts >= start + timedelta(minutes=4)
        for r in REPLICAS:
            if hot:
                timeouts[r] += 1
                emit_pool(pool_l, ts, r, 0, 18, 8, 4, timeouts[r])
                emit_http(http_l, ts, r, "504", 5, 8.0, "error")
            else:
                emit_pool(pool_l, ts, r, 10, 5, 0, 0, 0)
                emit_http(http_l, ts, r, "200", 6, 0.09, "success")
            health.append(health_row(ts, r, "/health/live", 200))
            health.append(health_row(ts, r, "/health/ready", 503 if hot else 200))
        emit_pg_gauge(
            pg_l,
            ts,
            {"idle": 4 if hot else 30, "active": 80 if hot else 10, "idle in transaction": 0},
        )
        ok_po += 9
        emit_payorbis(po_l, ts, 0.25, 0, ok_po)
        if hot and i % 3 == 0:
            logs.append(log_row(ts, "pay-1", "warning", "duration_ms=18420 query still running", {"query_preview": q}))
        if ts == mid:
            for r in REPLICAS:
                for _ in range(18):
                    rows.append(pg_row(pid, r, "active", q, ts, 25, wait="IO"))
                    pid += 1
                for _ in range(2):
                    rows.append(pg_row(pid, r, "idle", "COMMIT", ts, 1))
                    pid += 1
    folder = "IP-01-C"
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
    write_prom(folder, "http.prom", [("shopsphere_http_requests_total", "counter"), ("shopsphere_http_request_duration_seconds", "gauge")], http_l)
    write_prom(folder, "pg-stat.prom", [("shopsphere_pg_stat_activity", "gauge")], pg_l)
    write_prom(folder, "payorbis.prom", [("shopsphere_payorbis_request_duration_seconds", "gauge"), ("shopsphere_payorbis_unknown_outcomes_total", "counter"), ("shopsphere_payorbis_requests_total", "counter")], po_l)
    write_json(SCENARIOS / "metrics" / folder / "pg-stat-activity.json", {"captured_at": iso(mid), "rows": rows})
    write_jsonl(SCENARIOS / "logs" / folder / "payment-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)
    write_jsonl(SCENARIOS / "deployments" / folder / "events.jsonl", deploys)


def gen_d() -> None:
    start, end = parse_ts("2026-08-21T11:15:00Z"), parse_ts("2026-08-21T12:10:00Z")
    times = scrapes(start, end)
    pool_l, http_l, pg_l, po_l = [], [], [], []
    logs, health = [], []
    timeouts = {r: 0 for r in REPLICAS}
    ok_po = 0
    mid = times[len(times) // 2]
    rows: list[dict] = []
    pid = 4000
    for i, ts in enumerate(times):
        n_leak = min(22, 2 + i // 4)
        emit_pool(pool_l, ts, "pay-1", 0, n_leak, 0, 3 if n_leak > 15 else 0, timeouts["pay-1"])
        if n_leak > 18:
            timeouts["pay-1"] += 1
            emit_http(http_l, ts, "pay-1", "503", 4, 12.0, "error")
        else:
            emit_http(http_l, ts, "pay-1", "200", 5, 0.2, "success")
        for r in ("pay-2", "pay-3", "pay-4"):
            emit_pool(pool_l, ts, r, 8, 4, 0, 0, 0)
            emit_http(http_l, ts, r, "200", 5, 0.1, "success")
        emit_pg_gauge(pg_l, ts, {"idle": 20, "active": 6, "idle in transaction": n_leak})
        ok_po += 6
        emit_payorbis(po_l, ts, 0.9, 0, ok_po)  # slightly slow, not primary
        for r in REPLICAS:
            health.append(health_row(ts, r, "/health/live", 200))
            health.append(health_row(ts, r, "/health/ready", 503 if r == "pay-1" and n_leak > 18 else 200))
        if i % 10 == 0:
            logs.append(
                log_row(
                    ts,
                    "pay-1",
                    "error",
                    "unhandled exception in webhook after BEGIN",
                    {"handler": "payorbis_webhook"},
                )
            )
        if ts == mid:
            for _ in range(n_leak):
                rows.append(pg_row(pid, "pay-1", "idle in transaction", "BEGIN", ts, 600))
                pid += 1
            for r in ("pay-2", "pay-3"):
                for _ in range(6):
                    rows.append(pg_row(pid, r, "idle", "SELECT 1", ts, 1))
                    pid += 1
    folder = "IP-01-D"
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
    write_prom(folder, "http.prom", [("shopsphere_http_requests_total", "counter"), ("shopsphere_http_request_duration_seconds", "gauge")], http_l)
    write_prom(folder, "pg-stat.prom", [("shopsphere_pg_stat_activity", "gauge")], pg_l)
    write_prom(folder, "payorbis.prom", [("shopsphere_payorbis_request_duration_seconds", "gauge"), ("shopsphere_payorbis_unknown_outcomes_total", "counter"), ("shopsphere_payorbis_requests_total", "counter")], po_l)
    write_json(SCENARIOS / "metrics" / folder / "pg-stat-activity.json", {"captured_at": iso(mid), "rows": rows})
    write_jsonl(SCENARIOS / "logs" / folder / "payment-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)


def gen_e() -> None:
    start, end = parse_ts("2026-07-11T03:00:00Z"), parse_ts("2026-07-11T06:30:00Z")
    times = scrapes(start, end)
    pool_l, http_l, pg_l, po_l = [], [], [], []
    logs, health, deploys = [], [], []
    deploys.append(
        {
            "ts": "2026-07-11T02:48:00Z",
            "service": "payment-service",
            "env": "production",
            "artifact": "payment-service:1.12.4",
            "started_at": "2026-07-11T02:48:00Z",
            "finished_at": "2026-07-11T02:55:00Z",
            "config": {"POOL_RECYCLE_SECONDS": 900, "POOL_RECYCLE_JITTER_SECONDS": 0},
        }
    )
    ok_po = 0
    pulse_starts = []
    t = start + timedelta(minutes=15)
    while t <= end:
        pulse_starts.append(t)
        t += timedelta(seconds=900)

    def in_pulse(ts: datetime) -> bool:
        return any(abs((ts - p).total_seconds()) <= 30 for p in pulse_starts)

    mid_pulse = pulse_starts[2] if len(pulse_starts) > 2 else start
    trough = mid_pulse + timedelta(minutes=7)
    rows_peak: list[dict] = []
    rows_trough: list[dict] = []
    pid = 5000
    for ts in times:
        pulse = in_pulse(ts)
        for r in REPLICAS:
            if pulse:
                emit_pool(pool_l, ts, r, 0, 18, 9, 5, 1)
                emit_http(http_l, ts, r, "503", 20, 2.5, "error")
            else:
                emit_pool(pool_l, ts, r, 12, 4, 0, 0, 0)
                emit_http(http_l, ts, r, "200", 6, 0.1, "success")
            health.append(health_row(ts, r, "/health/live", 200))
            health.append(health_row(ts, r, "/health/ready", 503 if pulse else 200))
        emit_pg_gauge(
            pg_l,
            ts,
            {"idle": 8 if pulse else 40, "active": 90 if pulse else 12, "idle in transaction": 1},
        )
        ok_po += 11
        emit_payorbis(po_l, ts, 0.24, 0, ok_po)
        if ts == mid_pulse:
            for r in REPLICAS:
                for _ in range(22):
                    rows_peak.append(pg_row(pid, r, "active", "SELECT 1", ts, 0))
                    pid += 1
        if ts == trough:
            for r in REPLICAS:
                for _ in range(6):
                    rows_trough.append(pg_row(pid, r, "idle", "SELECT 1", ts, 1))
                    pid += 1
    folder = "IP-01-E"
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
    write_prom(folder, "http.prom", [("shopsphere_http_requests_total", "counter"), ("shopsphere_http_request_duration_seconds", "gauge")], http_l)
    write_prom(folder, "pg-stat.prom", [("shopsphere_pg_stat_activity", "gauge")], pg_l)
    write_prom(folder, "payorbis.prom", [("shopsphere_payorbis_request_duration_seconds", "gauge"), ("shopsphere_payorbis_unknown_outcomes_total", "counter"), ("shopsphere_payorbis_requests_total", "counter")], po_l)
    write_json(
        SCENARIOS / "metrics" / folder / "pg-stat-activity.json",
        {"peak": {"captured_at": iso(mid_pulse), "rows": rows_peak}, "trough": {"captured_at": iso(trough), "rows": rows_trough}},
    )
    write_jsonl(SCENARIOS / "logs" / folder / "payment-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)
    write_jsonl(SCENARIOS / "deployments" / folder / "events.jsonl", deploys)


def main() -> None:
    gen_a()
    gen_b()
    gen_c()
    gen_d()
    gen_e()
    print("generated IP-01-A .. IP-01-E")


if __name__ == "__main__":
    main()
