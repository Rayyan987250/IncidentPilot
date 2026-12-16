---
document_id: ARC-OBS-001
title: Logging, metrics, and health checks
document_type: architecture
service:
  - payment-service
  - order-service
  - notification-service
environment:
  - staging
  - production
version: 0.1.0
status: approved
knowledge_class: proposed_simulation
tags:
  - metrics
  - logging
  - health
related_documents:
  - ARC-SYS-001
  - ARC-IP-MAP-001
informed_by:
  - SRC-SRE-004
  - SRC-PROM-001
  - SRC-PROM-002
  - SRC-PROM-003
  - SRC-OWASP-004
  - SRC-PM-002
---

# Observability

**Proposed:** ShopSphere does not run Prometheus. Telemetry for IncidentPilot is **files** under `data/scenarios/` (later) using Prometheus metric names (`SRC-PROM-001`). IncidentPilot Phoenix traces are unrelated.

## Logs (`Proposed`)

JSON lines, UTC, field `ts`. Required: `service`, `env`, `level`, `msg`, `trace_id`.

Never: secrets, raw PAN, MsgGrid/PayOrbis tokens (`SRC-OWASP-004`).

Clock: production apps use NTP. Always compare log timestamps to scrape timestamps; skew is a first-class hypothesis (`RUN-GEN-002`).

## Metrics (`Proposed` names, golden signals `SRC-SRE-004`)

| Metric | Type | Labels | Use |
|--------|------|--------|-----|
| `shopsphere_http_requests_total` | counter | service, route, code | traffic/errors |
| `shopsphere_http_request_duration_seconds` | histogram | service, route, result=`success\|error` | latency split (`SRC-SRE-004`) |
| `shopsphere_db_pool_connections` | gauge | service, state=`idle\|checked_out\|pending` | App pool |
| `shopsphere_db_pool_acquire_timeouts_total` | counter | service | App pool |
| `shopsphere_pg_stat_activity` | gauge | datname, state | Server backends (`SRC-PG-003`) |
| `shopsphere_payorbis_requests_total` | counter | outcome | Provider |
| `shopsphere_payorbis_request_duration_seconds` | histogram | | Provider |
| `shopsphere_payorbis_unknown_outcomes_total` | counter | | Unknown captures |
| `rabbitmq_queue_messages_ready` | gauge | queue, vhost | Ready (`SRC-RMQ-005`) |
| `rabbitmq_queue_messages_unacked` | gauge | queue, vhost | Unacked |
| `rabbitmq_queue_messages` | gauge | queue=`*.dlq` | DLQ |
| `shopsphere_msggrid_requests_total` | counter | code | Provider HTTP class |
| `shopsphere_secret_key_info` | gauge | key_id, env | Bounded cardinality identity (`SRC-PROM-003`) |

Default scrape interval: **15s**. Coarser rollups can hide short bursts (`SRC-PM-001` principle); do not treat a 60s max as a complete picture.

## Health (`Proposed`)

| Endpoint | Check | Fail when |
|----------|-------|-----------|
| `/health/live` | process | never if up |
| `/health/ready` (payment) | pool checkout + `SELECT 1` | pool timeout or DB refuse (`SRC-PM-002`) |
| `/health/ready` (order) | DB + AMQP connect | broker down |
| `/health/ready` (notification) | secrets readable + AMQP | missing key file |

A legacy `/health` alias may still return 200 without checking the database. Always prefer `/health/ready` (`SRC-PM-002` principle).

## Alerting philosophy (`Research`)

Page on user-facing error rate / latency (`SRC-PROM-002`). Cause alerts (pool, queue, 401 count) are tickets, not pages — except Sev-1 burn.
