---
document_id: ARC-PAY-001
title: Payment Service architecture
document_type: architecture
service:
  - payment-service
environment:
  - staging
  - production
version: 0.1.0
status: approved
knowledge_class: proposed_simulation
tags:
  - payment
  - database
  - payorbis
related_documents:
  - ARC-DB-001
  - ARC-EXT-001
  - ARC-OBS-001
informed_by:
  - SRC-SQLA-001
  - SRC-PG-001
  - SRC-PG-003
  - SRC-STRIPE-001
  - SRC-STRIPE-002
  - SRC-PM-001
  - SRC-PM-002
---

# Payment Service

## Responsibility (`Proposed`)

Authorize and capture card payments for checkout. Owns `payment_intents` and `provider_attempts`. Does **not** own order line items.

HTTP (`Proposed`):

- `POST /v1/payments` — create intent, call PayOrbis, persist.
- `GET /v1/payments/{id}` — local state.
- `POST /internal/payments/{id}/reconcile` — GET PayOrbis charge by `provider_request_id` / idempotency key when local outcome is `unknown`.
- `GET /health/live` — process up.
- `GET /health/ready` — **must** checkout a pool connection and `SELECT 1` (`Research` lesson: `SRC-PM-002`).

## Database (`Proposed` simulation; Postgres behavior is `Research`)

Dedicated instance `shopsphere-postgres-payments`. **Not** IncidentPilot pgvector.

| GUC / setting | Value | Source |
|---------------|--------|--------|
| `max_connections` | 100 | `Research` default scale `SRC-PG-001`; value is `Proposed` |
| `superuser_reserved_connections` | 3 | `Research` default `SRC-PG-001` |
| App `pool_size` | 20 | `Proposed` (`SRC-SQLA-001` semantics) |
| App `max_overflow` | 10 | `Proposed` → max 30 app connections per replica |
| App `pool_timeout` | 30 s | `SRC-SQLA-001` default semantics |
| `pool_recycle` | 900 s **with ±90 s jitter** | `Proposed`; jitter from Clerk lesson `SRC-PM-001` |

Four replicas × 30 = 120 possible app connections vs 97 usable server slots (100 − 3 reserved). Headroom is tight by design: pool and server limits can be reached independently and must be diagnosed separately (`RUN-PAY-001`).

No PgBouncer (`Approved`).

## PayOrbis client (`Proposed`, informed by Stripe docs)

| Setting | Value | Why |
|---------|--------|-----|
| HTTP timeout | 10 s | Bounded wait; after timeout outcome is **unknown** (`SRC-STRIPE-001`) |
| Max retries | 2, exponential backoff 0.5s / 1s | Bounded; avoids retry storms (`SRC-PM-003`, `SRC-PM-006`) |
| Idempotency key | UUID v4 per **user-visible payment attempt**, reused on retry | `SRC-STRIPE-002` |
| Idempotency window | 24 h | `SRC-STRIPE-002` (Stripe API v1 analogue) |
| Circuit breaker | **none** | Approved v1 |

Local status enum: `created | pending | succeeded | failed | unknown`.

`unknown` is set when the socket times out or HTTP 5xx is returned without a body that confirms capture (`SRC-STRIPE-001`). Reconciliation is required before a **new** idempotency key is minted.

## Distinguishing connection problems (`Proposed` + research)

See `RUN-PAY-001` for the full procedure. Architecture guarantees these **independent** observations:

1. App pool gauges vs PostgreSQL backend counts (`SRC-SQLA-001`, `SRC-PG-001`).
2. `pg_stat_activity.state` including `idle in transaction` (`SRC-PG-003`).
3. Query duration and `wait_event` for active backends.
4. Recycle settings: production jitter is **on** (`POOL_RECYCLE_JITTER_SECONDS=90`). Diagnose periodic storms by comparing deploy config to spike period (`SRC-PM-001` principle).

## Logs (`Proposed`)

JSON: `ts`, `service=payment-service`, `trace_id`, `payment_id`, `idempotency_key`, `provider_request_id`, `pool_checked_out`, `outcome`. Never API keys (`SRC-OWASP-004`).
