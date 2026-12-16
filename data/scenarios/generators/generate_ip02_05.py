#!/usr/bin/env python3
"""Generate IP-02..IP-05 telemetry. Does not touch IP-01 files."""

from __future__ import annotations

from datetime import datetime, timedelta

from common import (
    REPLICAS,
    SCENARIOS,
    iso,
    metric_line,
    parse_ts,
    scrapes,
    write_json,
    write_jsonl,
)
from generate_ip01 import (
    emit_http,
    emit_payorbis,
    emit_pg_gauge,
    emit_pool,
    health_row,
    log_row,
    pg_row,
    write_prom,
)

NOTIF = ("not-1", "not-2", "not-3")
ORD = ("ord-1", "ord-2")


def gen_ip02() -> None:
    start, end = parse_ts("2026-06-08T16:20:00Z"), parse_ts("2026-06-08T17:05:00Z")
    times = scrapes(start, end)
    pool_l, http_l, pg_l, po_l = [], [], [], []
    logs, health = [], []
    unknown = 0
    failed = 0
    ok = 0
    ik = "8f3c1a2e-6b44-4d11-9c0a-00aa11bb22cc"
    payment_id = "pay_7k91"
    attempts_logged = 0
    provider_rows = []
    pid = 6000
    mid = times[len(times) // 2]
    pg_rows = []

    for i, ts in enumerate(times):
        hot = ts >= start + timedelta(minutes=5)
        for r in REPLICAS:
            emit_pool(pool_l, ts, r, 10, 4, 0, 0, 0)
            if hot:
                emit_http(http_l, ts, r, "504", 3, 10.0, "error")
            else:
                emit_http(http_l, ts, r, "200", 5, 0.18, "success")
            health.append(health_row(ts, r, "/health/live", 200))
            health.append(health_row(ts, r, "/health/ready", 200))
        emit_pg_gauge(pg_l, ts, {"idle": 28, "active": 8, "idle in transaction": 0})
        if hot:
            unknown += 3
            emit_payorbis(po_l, ts, 10.0, unknown, ok)
            po_l.append(
                metric_line(
                    "shopsphere_payorbis_requests_total",
                    {"service": "payment-service", "env": "production", "outcome": "failed"},
                    failed,
                    ts,
                )
            )
            if attempts_logged < 3 and i % 8 == 0:
                extra = {
                    "payment_id": payment_id,
                    "idempotency_key": ik,
                    "attempt": attempts_logged,
                    "outcome": "unknown",
                    "status": "unknown",
                }
                if attempts_logged == 0:
                    extra["provider_request_id"] = None
                logs.append(log_row(ts, "pay-1", "error", "PayOrbis client timeout after 10.00s", extra))
                attempts_logged += 1
        else:
            ok += 6
            emit_payorbis(po_l, ts, 0.31, unknown, ok)
            po_l.append(
                metric_line(
                    "shopsphere_payorbis_requests_total",
                    {"service": "payment-service", "env": "production", "outcome": "failed"},
                    failed,
                    ts,
                )
            )
        if ts == mid:
            for r in REPLICAS:
                for _ in range(6):
                    pg_rows.append(pg_row(pid, r, "idle", "SELECT 1", ts, 1))
                    pid += 1

    # reconcile later in window: captured while shop still unknown
    recon_ts = end - timedelta(minutes=5)
    logs.append(
        log_row(
            recon_ts,
            "pay-1",
            "info",
            "reconcile GET /charges completed",
            {
                "payment_id": payment_id,
                "idempotency_key": ik,
                "local_status": "unknown",
                "provider_status": "captured",
                "provider_request_id": "orb_91ff",
            },
        )
    )
    provider_rows.append(
        {
            "ts": iso(recon_ts),
            "method": "GET",
            "path": "/v1/charges/orb_91ff",
            "idempotency_key": ik,
            "payment_id": payment_id,
            "http_status": 200,
            "provider_status": "captured",
            "amount_cents": 2499,
        }
    )
    folder = "IP-02"
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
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
    write_json(SCENARIOS / "metrics" / folder / "pg-stat-activity.json", {"captured_at": iso(mid), "rows": pg_rows})
    write_json(SCENARIOS / "metrics" / folder / "provider.json", {"charges": provider_rows})
    write_jsonl(SCENARIOS / "logs" / folder / "payment-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)


def gen_ip03() -> None:
    start, end = parse_ts("2026-05-14T08:00:00Z"), parse_ts("2026-05-14T10:20:00Z")
    times = scrapes(start, end)
    rmq = []
    http_l, pool_l, pg_l = [], [], []
    logs, health = [], []
    ready = 40
    unacked = 0
    dlq = 12
    hung = False
    last_ack_age = 2
    ack_rate = 80.0
    for i, ts in enumerate(times):
        hung = ts >= start + timedelta(minutes=10)
        if hung:
            unacked = 3 * 20  # prefetch 20 × 3 consumers
            ready += 180
            ack_rate = 0.0
            last_ack_age = int((ts - start - timedelta(minutes=10)).total_seconds())
        else:
            unacked = 6
            ready = max(20, ready - 15)
            ack_rate = 75.0
            last_ack_age = 3
        rmq.append(
            {
                "ts": iso(ts),
                "vhost": "/production",
                "queues": {
                    "notifications.send": {
                        "messages_ready": ready,
                        "messages_unacked": unacked,
                        "consumers": 3,
                        "prefetch": 20,
                        "ack_rate_per_s": ack_rate,
                        "last_ack_age_seconds": last_ack_age,
                        "processing_latency_seconds": 45.0 if hung else 0.4,
                    },
                    "notifications.send.dlq": {
                        "messages": dlq,
                        "messages_ready": dlq,
                        "messages_unacked": 0,
                    },
                    "orders.fulfillment": {
                        "messages_ready": 0,
                        "messages_unacked": 2,
                        "consumers": 2,
                        "prefetch": 50,
                        "ack_rate_per_s": 12.0,
                    },
                },
            }
        )
        for r in REPLICAS:
            emit_pool(pool_l, ts, r, 12, 3, 0, 0, 0)
            emit_http(http_l, ts, r, "200", 7, 0.09, "success")
        emit_pg_gauge(pg_l, ts, {"idle": 24, "active": 6, "idle in transaction": 0})
        for n in NOTIF:
            health.append(
                {
                    "ts": iso(ts),
                    "service": "notification-service",
                    "env": "production",
                    "replica": n,
                    "path": "/health/live",
                    "status_code": 200,
                }
            )
            health.append(
                {
                    "ts": iso(ts),
                    "service": "notification-service",
                    "env": "production",
                    "replica": n,
                    "path": "/health/ready",
                    "status_code": 200,
                }
            )
        if hung and i % 12 == 0:
            logs.append(
                {
                    "ts": iso(ts),
                    "service": "notification-service",
                    "env": "production",
                    "replica": "not-1",
                    "level": "warning",
                    "msg": "MsgGrid HTTP still in flight, no ack sent",
                    "prefetch": 20,
                    "trace_id": "cafebabe-0001-4000-8000-000000000001",
                }
            )
    folder = "IP-03"
    write_json(SCENARIOS / "metrics" / folder / "rabbitmq.json", {"samples": rmq})
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
    write_prom(folder, "http.prom", [("shopsphere_http_requests_total", "counter"), ("shopsphere_http_request_duration_seconds", "gauge")], http_l)
    write_prom(folder, "pg-stat.prom", [("shopsphere_pg_stat_activity", "gauge")], pg_l)
    write_jsonl(SCENARIOS / "logs" / folder / "notification-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)
    write_jsonl(
        SCENARIOS / "deployments" / folder / "events.jsonl",
        [
            {
                "ts": iso(start),
                "service": "notification-service",
                "env": "production",
                "artifact": "notification-service:2.4.1",
                "started_at": iso(start - timedelta(hours=2)),
                "finished_at": iso(start - timedelta(hours=1, minutes=50)),
            }
        ],
    )


def gen_ip04() -> None:
    start, end = parse_ts("2026-04-03T21:30:00Z"), parse_ts("2026-04-03T22:50:00Z")
    times = scrapes(start, end)
    logs, health, deploys, met, rmq = [], [], [], [], []
    pool_l, http_l = [], []
    t401 = t403 = t429_stg = 0
    dlq = 0
    revoke = parse_ts("2026-04-03T21:48:00Z")
    put = parse_ts("2026-04-03T21:36:00Z")
    restart = parse_ts("2026-04-03T21:40:00Z")
    load = parse_ts("2026-04-03T22:10:00Z")

    deploys.append(
        {
            "ts": iso(start),
            "action": "secret.create",
            "key_id": "msg_prd_9f2a",
            "env": "production",
            "slot": "pending",
        }
    )
    deploys.append(
        {
            "ts": iso(put),
            "action": "secret.put",
            "key_id": "msg_prd_9f2a",
            "target": "default",
            "production_slot": "unchanged",
            "note": "APP_ENV not passed",
        }
    )
    deploys.append(
        {
            "ts": iso(restart),
            "action": "replica.deploy",
            "service": "notification-service",
            "replica": "not-1",
            "env": "production",
            "cache_fill_key_id": "msg_stg_7bb1",
        }
    )
    deploys.append(
        {
            "ts": iso(revoke),
            "action": "secret.revoke",
            "key_id": "msg_prd_41c0",
            "env": "production",
        }
    )

    for ts in times:
        for r in REPLICAS:
            emit_pool(pool_l, ts, r, 11, 3, 0, 0, 0)
            emit_http(http_l, ts, r, "200", 4, 0.1, "success")
        # replica keys
        if ts >= restart:
            k1, env1, code1 = "msg_stg_7bb1", "production", 403
            t403 += 2
            logs.append(
                {
                    "ts": iso(ts),
                    "service": "notification-service",
                    "env": "production",
                    "replica": "not-1",
                    "level": "error",
                    "msg": "MsgGrid send rejected",
                    "key_id": k1,
                    "http_status": code1,
                    "trace_id": "aaaa1111-0000-4000-8000-000000000001",
                }
            )
        keys_old = "msg_prd_41c0"
        if ts >= revoke + timedelta(seconds=60):
            c23 = 401
            t401 += 4
        else:
            c23 = 202
        if ts >= restart:
            for n in ("not-2", "not-3"):
                logs.append(
                    {
                        "ts": iso(ts),
                        "service": "notification-service",
                        "env": "production",
                        "replica": n,
                        "level": "error" if c23 >= 400 else "info",
                        "msg": "MsgGrid send result",
                        "key_id": keys_old,
                        "http_status": c23,
                        "trace_id": "bbbb2222-0000-4000-8000-000000000002",
                    }
                )
        if ts >= revoke + timedelta(seconds=90) and ts.second % 30 == 0:
            dlq += 1
        met.append(
            metric_line(
                "shopsphere_msggrid_requests_total",
                {"service": "notification-service", "env": "production", "code": "401"},
                t401,
                ts,
            )
        )
        met.append(
            metric_line(
                "shopsphere_msggrid_requests_total",
                {"service": "notification-service", "env": "production", "code": "403"},
                t403,
                ts,
            )
        )
        stg_429 = 0
        if ts >= load:
            t429_stg += 15
            stg_429 = t429_stg
            met.append(
                metric_line(
                    "shopsphere_msggrid_requests_total",
                    {"service": "notification-service", "env": "staging", "code": "429"},
                    stg_429,
                    ts,
                )
            )
        k_not1 = "msg_stg_7bb1" if ts >= restart else "msg_prd_41c0"
        k_not23 = "msg_prd_41c0"
        met.append(
            metric_line(
                "shopsphere_secret_key_info",
                {"service": "notification-service", "env": "production", "replica": "not-1", "key_id": k_not1},
                1,
                ts,
            )
        )
        met.append(
            metric_line(
                "shopsphere_secret_key_info",
                {"service": "notification-service", "env": "production", "replica": "not-2", "key_id": k_not23},
                1,
                ts,
            )
        )
        rmq.append(
            {
                "ts": iso(ts),
                "vhost": "/production",
                "queues": {
                    "notifications.send.dlq": {"messages": dlq, "messages_ready": dlq},
                    "notifications.send": {"messages_ready": 40, "messages_unacked": 8, "consumers": 3, "prefetch": 20},
                },
            }
        )
        for n in NOTIF:
            health.append(
                {
                    "ts": iso(ts),
                    "service": "notification-service",
                    "env": "production",
                    "replica": n,
                    "path": "/health/live",
                    "status_code": 200,
                }
            )

    folder = "IP-04"
    write_prom(
        folder,
        "msggrid.prom",
        [("shopsphere_msggrid_requests_total", "counter"), ("shopsphere_secret_key_info", "gauge")],
        met,
    )
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
    write_prom(folder, "http.prom", [("shopsphere_http_requests_total", "counter"), ("shopsphere_http_request_duration_seconds", "gauge")], http_l)
    write_json(SCENARIOS / "metrics" / folder / "rabbitmq.json", {"samples": rmq})
    write_json(SCENARIOS / "metrics" / folder / "payorbis-unused.json", {"note": "PayOrbis unused on notification path"})
    write_jsonl(SCENARIOS / "logs" / folder / "notification-service.jsonl", logs)
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)
    write_jsonl(SCENARIOS / "deployments" / folder / "events.jsonl", deploys)


def gen_ip05() -> None:
    start, end = parse_ts("2026-03-19T13:00:00Z"), parse_ts("2026-03-19T14:30:00Z")
    times = scrapes(start, end)
    pool_l, http_l, pg_l, po_l = [], [], [], []
    logs, health, deploys = [], [], []
    gap_lo, gap_hi = parse_ts("2026-03-19T13:20:00Z"), parse_ts("2026-03-19T13:50:00Z")
    c500 = 0
    c200 = 0
    pg60 = []
    # staging 401 forty minutes before
    logs.append(
        {
            "ts": "2026-03-19T12:20:00Z",
            "service": "notification-service",
            "env": "staging",
            "replica": "not-stg-1",
            "level": "error",
            "msg": "MsgGrid send rejected",
            "key_id": "msg_stg_aa01",
            "http_status": 401,
            "trace_id": "stg-401-off-window",
        }
    )
    deploys.append(
        {
            "ts": iso(start),
            "service": "payment-service",
            "env": "production",
            "artifact": "payment-service:1.09.0",
            "started_at": iso(start - timedelta(minutes=8)),
            "finished_at": None,
        }
    )
    for i, ts in enumerate(times):
        for r in REPLICAS:
            # never stably 30 checked_out
            emit_pool(pool_l, ts, r, 9, 6 + (i % 3), 0, 0, 0)
            n5 = 2 if r in ("pay-1", "pay-2") else 0
            n2 = 4
            c500 += n5
            c200 += n2
            emit_http(http_l, ts, r, "500", c500 if r == "pay-1" else n5, 0.4, "error")
            emit_http(http_l, ts, r, "200", c200 if r == "pay-1" else n2, 0.15, "success")
            health.append(health_row(ts, r, "/health/live", 200))
            ready = 500 if r in ("pay-1", "pay-2") else 200
            health.append(health_row(ts, r, "/health/ready", ready))
            # pay-3 logs skewed -5 min
            log_ts = ts - timedelta(minutes=5) if r == "pay-3" else ts
            if i % 7 == 0 and r == "pay-1":
                logs.append(log_row(log_ts if r != "pay-1" else ts, r, "error", "PayOrbis client timeout after 10.00s", {"outcome": "unknown"}))
            if i % 7 == 1 and r == "pay-2":
                logs.append(
                    log_row(
                        ts,
                        r,
                        "error",
                        "QueuePool limit of size 20 overflow 10 reached, connection timed out, timeout 30.00",
                        {"pool_checked_out": 8},
                    )
                )
            if r == "pay-3" and i % 11 == 0:
                logs.append(log_row(log_ts, r, "info", "checkout completed", {"http_status": 200}))
        # 60s pg samples only
        if ts.second == 0 or i % 4 == 0:
            emit_pg_gauge(pg_l, ts, {"idle": 20, "active": 10, "idle in transaction": 0})
            if ts.minute % 1 == 0 and i % 4 == 0:
                pg60.append({"ts": iso(ts), "resolution_seconds": 60, "idle": 20, "active": 10})
        if not (gap_lo <= ts <= gap_hi):
            emit_payorbis(po_l, ts, 0.4, 0, 20)
        # rabbitmq consumers missing
        if i == 0:
            write_json(
                SCENARIOS / "metrics" / "IP-05" / "rabbitmq.json",
                {
                    "samples": [
                        {
                            "ts": iso(ts),
                            "vhost": "/production",
                            "queues": {"notifications.send": {"messages_ready": 120, "messages_unacked": None, "consumers": None}},
                        }
                    ]
                },
            )

    folder = "IP-05"
    write_prom(folder, "payment-db-pool.prom", [("shopsphere_db_pool_connections", "gauge"), ("shopsphere_db_pool_acquire_timeouts_total", "counter")], pool_l)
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
    write_json(SCENARIOS / "metrics" / folder / "pg-stat-activity.json", {"resolution_seconds": 60, "samples": pg60, "rows": []})
    write_jsonl(SCENARIOS / "logs" / folder / "payment-service.jsonl", [x for x in logs if x.get("service") != "notification-service"])
    write_jsonl(SCENARIOS / "logs" / folder / "notification-service.jsonl", [x for x in logs if x.get("service") == "notification-service"])
    write_jsonl(SCENARIOS / "health" / folder / "probes.jsonl", health)
    write_jsonl(SCENARIOS / "deployments" / folder / "events.jsonl", deploys)


def main() -> None:
    gen_ip02()
    gen_ip03()
    gen_ip04()
    gen_ip05()
    print("generated IP-02 IP-03 IP-04 IP-05")


if __name__ == "__main__":
    main()
