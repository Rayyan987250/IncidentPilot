---
document_id: ARC-Q-001
title: ShopSphere RabbitMQ topology
document_type: architecture
service:
  - order-service
  - notification-service
environment:
  - staging
  - production
version: 0.1.0
status: approved
knowledge_class: proposed_simulation
tags:
  - rabbitmq
  - queue
related_documents:
  - ARC-ORD-001
  - ARC-NOT-001
informed_by:
  - SRC-RMQ-001
  - SRC-RMQ-002
  - SRC-RMQ-003
  - SRC-RMQ-004
  - SRC-RMQ-005
---

# RabbitMQ topology

**Proposed** names; **behavior** from official RabbitMQ docs.

```mermaid
flowchart TB
  Pub["order-service publisher"] --> X["exchange orders (topic)"]
  X -->|"order.confirmed"| Qn["queue notifications.send"]
  X -->|"order.confirmed"| Qf["queue orders.fulfillment"]
  X -->|"payment.failed"| Qn
  Qn --> DLX["exchange notifications.dlx"]
  DLX --> DLQ["queue notifications.send.dlq"]
  Qf --> DLXf["exchange orders.dlx"]
  DLXf --> DLQf["queue orders.fulfillment.dlq"]
```

| Object | Args (`Proposed`) | Doc behavior (`Research`) |
|--------|-------------------|---------------------------|
| `notifications.send` | durable, `x-dead-letter-exchange=notifications.dlx` | Nack `requeue=false`, TTL, or overflow → DLX (`SRC-RMQ-004`) |
| `x-max-length` | 100000 on send queue | **Ready** messages count; **unacked do not** (`SRC-RMQ-005`) |
| Prefetch | 20 (notification), 50 (fulfillment) | Unacked window (`SRC-RMQ-002`, `SRC-RMQ-003`) |
| Ack | manual | Crash ⇒ redeliver; hang ⇒ unacked grows (`SRC-RMQ-002`) |

Vhosts: `/production`, `/staging`. Users: `ord_pub`, `not_con` with least privilege (`Proposed`).

## Required broker observations (`Proposed`)

Operations dashboards must show **ready**, **unacknowledged**, **DLQ depth**, consumer count, and ack rate. “Queue depth” alone is not defined in RabbitMQ the way people assume: unacked messages do not count toward classic `x-max-length` (`SRC-RMQ-005`). See `RUN-ORD-001`.
