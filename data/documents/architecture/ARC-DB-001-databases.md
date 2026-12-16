---
document_id: ARC-DB-001
title: ShopSphere database architecture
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
  - postgresql
related_documents:
  - ARC-PAY-001
informed_by:
  - SRC-PG-001
  - SRC-PG-003
  - SRC-SQLA-001
---

# Databases

Three **separate** PostgreSQL 16 instances (`Proposed`). None of them is IncidentPilot’s vector database.

| Instance | DB name | App role | `max_connections` | Superuser reserved |
|----------|---------|----------|-------------------|--------------------|
| payments | `payments` | `pay_app` | 100 | 3 |
| orders | `orders` | `ord_app` | 50 | 3 |
| notifications | `notifications` | `not_app` | 40 | 3 |

`Research`: reserved slots exist so admins can still connect when ordinary slots are gone (`SRC-PG-001`, `SRC-PM-002`).

## Payment schema (logical, `Proposed`)

- `payment_intents(id, order_id, amount_cents, currency, status, idempotency_key, created_at, updated_at)`
- `provider_attempts(id, payment_id, provider_request_id, http_status, duration_ms, outcome, error_class, created_at)`

Unique `(idempotency_key)` on intents.

## Diagnostic views (`Research` + `Proposed` queries)

Engineers inspect `pg_stat_activity` columns documented in `SRC-PG-003`: `state`, `wait_event`, `query_start`, `state_change`, `application_name`, `backend_type`.

Illustrative (not live data):

```sql
SELECT state, count(*) 
FROM pg_stat_activity
WHERE backend_type = 'client backend' AND datname = 'payments'
GROUP BY state;
```

## Pool vs server (`Research`)

SQLAlchemy QueuePool checkout timeout is an **application** event (`SRC-SQLA-001`). It can fire while the server still has free slots. Conversely the server can refuse connections while the app pool still has idle local sockets that are stale—`pool_pre_ping` is **on** (`Proposed`).
