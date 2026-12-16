---
document_id: CO-DEP-001
title: ShopSphere dependency reference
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
  - dependencies
related_documents:
  - ARC-SYS-001
  - ARC-EXT-001
  - ARC-Q-001
informed_by:
  - SRC-SRE-004
---

# Dependencies

Synchronous (caller blocks):

| From | To | Protocol | Failure visible as |
|------|-----|----------|--------------------|
| Client | payment-service | HTTPS | Checkout 5xx/timeout |
| Client | order-service | HTTPS | Order 5xx |
| order-service | payment-service | HTTP `/internal/payments/{id}` | Confirm blocked |
| payment-service | PayOrbis | HTTPS | Provider latency/errors |
| notification-service | MsgGrid | HTTPS | Auth/send failures |
| *-service | own Postgres | TCP 5432 | Pool/server errors |

Asynchronous:

| From | To | Mechanism |
|------|-----|-----------|
| order-service | RabbitMQ exchange `orders` | Publish persistent |
| notification-service | queue `notifications.send` | Consume manual ack |
| order-service | queue `orders.fulfillment` | Consume manual ack (stub worker) |

**Critical path for revenue:** PayOrbis + `shopsphere_payments` + payment-service. RabbitMQ lag delays notifications, not card capture (`Proposed`).
