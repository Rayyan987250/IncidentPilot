---
document_id: CO-CFG-001
title: ShopSphere environment and configuration reference
document_type: company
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
  - configuration
related_documents:
  - ARC-PAY-001
  - ARC-Q-001
  - ARC-OBS-001
informed_by:
  - SRC-SQLA-001
  - SRC-PG-001
  - SRC-RMQ-002
  - SRC-STRIPE-002
---

# Configuration reference (proposed)

All values are **simulation design**, not live infrastructure. PostgreSQL GUC *meanings* follow `SRC-PG-001`.

## payment-service

| Key | Prod | Staging |
|-----|------|---------|
| `DATABASE_URL` | postgres://pay_app@shopsphere-postgres-payments:5432/payments | same host pattern, db `payments_stg` |
| `POOL_SIZE` | 20 | 5 |
| `MAX_OVERFLOW` | 10 | 5 |
| `POOL_TIMEOUT_SECONDS` | 30 | 30 |
| `POOL_RECYCLE_SECONDS` | 900 | 900 |
| `POOL_RECYCLE_JITTER_SECONDS` | 90 | 90 |
| `PAYORBIS_BASE_URL` | https://api.payorbis.test/v1 | https://api.staging.payorbis.test/v1 |
| `PAYORBIS_TIMEOUT_SECONDS` | 10 | 10 |
| `PAYORBIS_MAX_RETRIES` | 2 | 2 |
| `APP_ENV` | production | staging |

## order-service

| Key | Prod |
|-----|------|
| `RABBITMQ_URL` | amqp://ord_pub@shopsphere-rabbitmq:5672/%2Fproduction |
| `PUBLISH_CONFIRM` | true |
| `PAYMENT_BASE_URL` | http://payment-service:8081 |

## notification-service

| Key | Prod |
|-----|------|
| `RABBITMQ_URL` | amqp://not_con@shopsphere-rabbitmq:5672/%2Fproduction |
| `PREFETCH` | 20 |
| `SECRET_CACHE_TTL_SECONDS` | 60 |
| `MSGGRID_BASE_URL` | https://api.msggrid.test/v3 |
| `APP_ENV` | production |

IncidentPilot env vars (`DATABASE_URL` asyncpg on localhost:5432 `incidentpilot`) **must not** appear here.
