---
document_id: ARC-SYS-001
title: ShopSphere system architecture (draft for approval)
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
  - architecture
  - shopsphere
related_documents:
  - CO-OVERVIEW-001
  - ARC-PAY-001
  - ARC-ORD-001
  - ARC-NOT-001
  - ARC-DB-001
  - ARC-Q-001
  - ARC-EXT-001
  - ARC-OBS-001
  - ARC-IP-MAP-001
informed_by:
  - SRC-SRE-004
  - SRC-PG-001
  - SRC-RMQ-001
  - SRC-PROM-001
  - SRC-STRIPE-001
  - SRC-OWASP-001
---

# ShopSphere system architecture

**Knowledge class:** this document is a **proposed simulation design**. It is not IncidentPilot runtime architecture. IncidentPilot remains a FastAPI investigator with its own PostgreSQL + pgvector and Phoenix; those are not ShopSphere production.

**Researched facts** are labeled `Research` and cite `SRC-*`. **Proposed numbers and names** are labeled `Proposed`.

## Boundary with IncidentPilot

| System | Role | Storage |
|--------|------|---------|
| IncidentPilot | Investigator application in this git repo | Compose Postgres (vectors, later evidence), Phoenix |
| ShopSphere | Fictional e-commerce under investigation | Simulated telemetry and docs only (no ShopSphere containers in v1) |

Do not point Payment Service at IncidentPilot’s `DATABASE_URL`.

## Company context (`Proposed`)

ShopSphere is a mid-size e-commerce platform. Customers place orders, pay through a card processor, and receive email/SMS. Engineering owns three backend services plus a small platform set (Postgres, RabbitMQ, secrets store). There is no Kubernetes swarm, Redis cache tier, Kafka, PgBouncer, or circuit-breaker library in v1 (approved 2026-12-16).

## Logical topology (`Proposed`)

```mermaid
flowchart LR
  Client["Browser / checkout"] --> Edge["TLS edge / API gateway"]
  Edge --> Pay["payment-service"]
  Edge --> Ord["order-service"]
  Pay --> PayDB[("shopsphere_payments PostgreSQL")]
  Pay --> Orbis["PayOrbis HTTPS API"]
  Ord --> OrdDB[("shopsphere_orders PostgreSQL")]
  Ord --> RMQ["RabbitMQ"]
  RMQ --> OrdC["order-service consumers"]
  RMQ --> NotC["notification-service consumers"]
  NotC --> NotDB[("shopsphere_notifications PostgreSQL")]
  NotC --> Msg["MsgGrid HTTPS API"]
  Pay -. "HTTP authorize/capture status" .-> Ord
```

Synchronous path: checkout → Payment Service → PayOrbis; Payment Service persists intent locally then Order Service records the order.

Asynchronous path: Order Service publishes `order.confirmed` (and related events) to RabbitMQ; Notification Service consumes and calls MsgGrid.

## Environments (`Proposed`)

| Environment | Purpose | Secrets | RabbitMQ vhost |
|-------------|---------|---------|----------------|
| `staging` | Pre-prod | Distinct key IDs | `/staging` |
| `production` | Customer traffic | Distinct key IDs | `/production` |

Each service replica reads `APP_ENV`. Credential rotation must target the matching env (`SRC-PM-004` analogue). A process-local **config cache** (in-memory, 60s TTL) holds the last loaded `key_id` so rotation can be incomplete if cache is not invalidated (`SRC-PM-005` analogue).

## What is out of v1 (`Proposed`, approved)

PgBouncer, Redis, Kafka, Celery, Kubernetes, live Prometheus/Alertmanager, live RabbitMQ in IncidentPilot compose, circuit breakers.

## Related specs

Service internals: `ARC-PAY-001`, `ARC-ORD-001`, `ARC-NOT-001`. Data: `ARC-DB-001`. Queues: `ARC-Q-001`. Providers: `ARC-EXT-001`. Observability: `ARC-OBS-001`. Scenario evidence design: `ARC-IP-MAP-001`.
