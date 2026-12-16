---
document_id: CO-INV-001
title: ShopSphere service inventory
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
  - inventory
related_documents:
  - CO-DEP-001
  - ARC-SYS-001
informed_by: []
---

# Service inventory

All rows are **proposed simulation**. Runtime language is Python 3.11 + sync SQLAlchemy `QueuePool` so pool semantics match `SRC-SQLA-001` (not HikariCP in-process, though Hikari concepts inform leak timeouts: `SRC-HIKARI-001`).

| ID | Process name | Port | Replicas (prod, proposed) | Datastore | Outbound |
|----|--------------|------|---------------------------|-----------|----------|
| `payment-service` | `shopsphere-payment` | 8081 | 4 | `shopsphere_payments` | PayOrbis |
| `order-service` | `shopsphere-order` | 8082 | 3 | `shopsphere_orders` | payment-service HTTP, RabbitMQ |
| `notification-service` | `shopsphere-notification` | 8083 | 3 | `shopsphere_notifications` | RabbitMQ consume, MsgGrid |

Shared platform (simulated, not IncidentPilot compose):

| ID | Role |
|----|------|
| `shopsphere-postgres-payments` | PostgreSQL 16, DB `payments` |
| `shopsphere-postgres-orders` | PostgreSQL 16, DB `orders` |
| `shopsphere-postgres-notifications` | PostgreSQL 16, DB `notifications` |
| `shopsphere-rabbitmq` | RabbitMQ 3.13, AMQP 0-9-1 |
| `shopsphere-secrets` | Internal secrets API (file-backed in simulation) |

Health listen paths: see `ARC-OBS-001`.
