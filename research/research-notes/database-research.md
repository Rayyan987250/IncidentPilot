# Database connection pool research (IP-01)

Informed by: SRC-PG-001, SRC-PG-002, SRC-PG-003, SRC-SQLA-001, SRC-SQLA-002, SRC-HIKARI-001, SRC-PM-001, SRC-PM-002, SRC-PRAC-001, SRC-PRAC-002.

## Layers (do not collapse them)

1. **PostgreSQL server** — each client session is a backend. `max_connections` is a start-time cap (default often 100). PostgreSQL sizes some memory from this value; raising it is not a free capacity increase (SRC-PG-001). `superuser_reserved_connections` (default 3) is meant as emergency admin headroom.
2. **Optional pooler** (PgBouncer, etc.) — clients talk to the pooler; `pg_stat_activity` shows **server** backends, not every waiting client.
3. **Application pool** — SQLAlchemy `QueuePool` (`pool_size` default 5, `max_overflow` 10, `timeout` 30s) or HikariCP (`maximumPoolSize` default 10, `connectionTimeout` 30s, optional `leakDetectionThreshold`).

**Proposed ShopSphere (pending approval):** Payment Service uses an **in-process SQLAlchemy-style pool** against a **dedicated ShopSphere payments Postgres**, not IncidentPilot’s compose database. No PgBouncer in v1 unless we later need it for a scenario. This keeps diagnostics to two layers (app pool vs server).

## Official diagnostic surface (PostgreSQL)

`pg_stat_activity` (SRC-PG-003) one row per server process. States that matter:

| `state` | Meaning |
|---------|---------|
| `active` | Executing a query. May also have `wait_event` if blocked. |
| `idle` | Waiting for the next client command. Normal for pooled sessions. |
| `idle in transaction` | Open transaction, no query. Holds locks; blocks cleanup. Classic leak/stuck-app signal. |
| `idle in transaction (aborted)` | Error in txn; still needs rollback. |

Useful columns: `backend_type`, `application_name`, `wait_event_type` / `wait_event`, `query_start`, `state_change`, `query` (truncated unless `track_activity_query_size` raised).

`pg_stat_activity` **cannot** show threads waiting **inside** the application pool. App metrics must cover: pool size, checked-out count, wait time for checkout, timeouts.

## Distinguishing failure modes (engineering principle, not ShopSphere fact)

| Observation | Supports | Weakens |
|-------------|---------|---------|
| Many `active` backends, high CPU/IO, long `query` | DB overload / slow SQL | Simple “forgot to close connection” |
| Many `idle in transaction`, old `state_change` | App leak / missing commit | “Postgres is slow” as sole cause |
| App timeout acquiring pool conn; server `numbackends` well below `max_connections` | **App pool** exhausted | Server maxed out |
| Server at `max_connections`; even admin cannot connect | Server slots exhausted | Need reserved superuser slot (SRC-PG-001, SRC-PM-002) |
| Periodic spikes matching pool `maxLifetime` | Synchronized recycle (SRC-PM-001) | Random traffic |

## Public incidents (verified)

- **Clerk 2025 (SRC-PM-001):** minor Postgres upgrade removed an accidental rate limit on connection grant; Cloud Run pools with 15-minute max lifetime synchronized (“bus bunching”). Diagnosis hard: 60s metric buckets, overlapping fraud load, coincidental cron jobs, freeze of deploys *removed* the stagger that had been helping. Fix: **jitter** on connection lifetime.
- **Buttondown (SRC-PM-002):** DB CPU/query health fine; hit connection ceiling. Health check did not acquire a connection. Second hit: no reserved admin slot, so the recovery tool needed the exhausted resource.
- **Practitioner (SRC-PRAC-001):** session-mode PgBouncer + long-lived workers pinned server connections. Not official docs; the *mode* lesson is still valid.
- **GitHub May 2023 (SRC-PM-006):** a change *intended* to prevent connection saturation contributed to failover pain; separate day: retry-on-timeout amplified DB write latency.

## Metrics we should *plan* (proposed)

- App: `db_pool_connections{state="checked_out|idle|pending"}`, `db_pool_acquire_seconds`, timeout count.
- Postgres exporter-style: `pg_stat_activity` counts by `state`, `pg_settings.max_connections`.
- Do **not** invent PostgreSQL GUCs. Use names from SRC-PG-001 only.
