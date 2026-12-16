---
document_id: ARC-ORD-001
title: Order Service architecture
document_type: architecture
service:
  - order-service
environment:
  - staging
  - production
version: 0.1.0
status: approved
knowledge_class: proposed_simulation
tags:
  - order
  - rabbitmq
related_documents:
  - ARC-Q-001
  - ARC-PAY-001
  - ARC-DB-001
informed_by:
  - SRC-RMQ-001
  - SRC-RMQ-002
  - SRC-PROM-001
---

# Order Service

## Responsibility (`Proposed`)

Create and confirm orders after payment authorization. Persist order records. Publish domain events to RabbitMQ. Run a **fulfillment consumer** (stub: marks `fulfillment_status=queued`).

HTTP:

- `POST /v1/orders`
- `GET /v1/orders/{id}`
- `GET /health/live`, `GET /health/ready` (own Postgres `SELECT 1` + RabbitMQ management ping)

## Data (`Proposed`)

Database `shopsphere_orders`, `max_connections=50`, app pool 10+5 overflow.

Tables (logical): `orders`, `order_items`, `outbox_events` (publish after commit).

## Communication (`Proposed`)

1. Validate cart.
2. Call payment-service (sync).
3. If payment `succeeded`, insert order + outbox.
4. Publisher confirms to exchange `orders` (`SRC-RMQ-002` publisher confirms recommended).
5. If payment `unknown`, order stays `pending_payment`; do **not** publish `order.confirmed`.

## Consumers (`Proposed`)

| Queue | Prefetch | Ack | Worker |
|-------|----------|-----|--------|
| `orders.fulfillment` | 50 | manual | order-service |
| (notifications owned by notification-service) | | | |

Prefetch 50 is in the documented 100–300 throughput band’s conservative side (`SRC-RMQ-002`). Auto-ack is **disabled**.
