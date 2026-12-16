---
document_id: RUN-PAY-001
title: Payment database connectivity troubleshooting
document_type: runbook
service:
  - payment-service
environment:
  - staging
  - production
version: 1.0.0
status: approved
tags:
  - database
  - connection-pool
  - payment
related_documents:
  - ARC-PAY-001
  - ARC-DB-001
  - POL-EVD-001
informed_by:
  - SRC-PG-001
  - SRC-PG-003
  - SRC-SQLA-001
  - SRC-PM-001
  - SRC-PM-002
---

# Payment database connectivity troubleshooting

## Metadata

Owner: Payments. Last reviewed: 2026-12-16.

## Purpose

Diagnose checkout failures or latency that may involve **application connection pools** or **PostgreSQL backends**. Do not assume a single mechanism.

## Scope

payment-service and `shopsphere-postgres-payments` only. Not IncidentPilot’s database. Not PayOrbis until this runbook’s provider-negative checks pass (`RUN-PAY-002`).

## Symptoms

Elevated `POST /v1/payments` latency or 5xx; `/health/ready` failing while `/health/live` is up; logs mentioning pool timeout or `too many connections`.

## Technical context

**Research:** PostgreSQL `max_connections` is a server cap; reserved superuser slots exist for emergencies (`SRC-PG-001`). `pg_stat_activity.state` values include `active`, `idle`, `idle in transaction` (`SRC-PG-003`). SQLAlchemy QueuePool checkout timeout is an **app** event (`SRC-SQLA-001`).

**Proposed ShopSphere:** pool_size 20 + overflow 10 per replica; 4 prod replicas; jittered recycle 900±90s (`CO-CFG-001`).

## Relevant logs

Fields: `pool_checked_out`, SQLSTATE, `application_name`. Illustrative (not a live incident): `QueuePool limit of size 30 overflow 0 reached, connection timed out`.

## Relevant metrics

`shopsphere_db_pool_connections`, `shopsphere_db_pool_acquire_timeouts_total`, `shopsphere_pg_stat_activity{state=...}`. Compare **app checked_out** to **server backend count**.

## Possible causes (hypotheses until evidenced)

1. App pool exhausted while the server still has slots.
2. Server slots exhausted (`max_connections` minus reserved).
3. Long `active` queries holding backends.
4. Sessions `idle in transaction` (leak / missing COMMIT).
5. Periodic connect storms (recycle alignment) — confirm **config jitter** and spike **period** (`SRC-PM-001` principle).
6. Something else (provider, deploy) — do not stop at the first graph.

## Diagnostic steps

1. Split success vs error latency (`SRC-SRE-004`).
2. Read pool gauges and timeout counters **per replica**.
3. Snapshot `pg_stat_activity` grouped by `state` and `application_name`.
4. Note `wait_event` and `query_start` for `active` rows.
5. Compare `/health/live` vs `/health/ready` (`SRC-PM-002`: probes that skip DB lie).
6. Check deploy/config for pool recycle and jitter — not every spike is traffic.
7. Confirm PayOrbis histograms are not the dominant delay.

## Expected findings and interpretation

| Observation | Supports | Weakens |
|-------------|---------|---------|
| checked_out at pool max, backends << usable slots | App pool | Server maxed |
| backends ≈ usable slots, `too many connections` | Server | App-only story |
| many `active`, long `query` | Slow SQL | Pure leak |
| many `idle in transaction`, old `state_change` | Leak | Slow SQL |
| healthy troughs + regular period ≈ recycle | Recycle herd | Steady leak |
| CPU low, connections high | Not “DB overloaded” alone | |

## Safe troubleshooting

Use **reserved superuser** if ordinary logins fail (`SRC-PG-001`). Prefer cancelling a known bad query over restarting primary. Do not raise `max_connections` as the first change (memory is sized from it).

## Escalation

Sev-1 if checkout SLO burning and diagnosis unclear after 20 minutes (`POL-ESC-001`). DBA if you need to kill sessions.

## Known limitations

`pg_stat_activity` does not show threads waiting **inside** the app pool. Coarse metric buckets can hide short connect storms (`SRC-PM-001`).
