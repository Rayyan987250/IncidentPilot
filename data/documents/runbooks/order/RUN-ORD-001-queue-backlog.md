---
document_id: RUN-ORD-001
title: Order and notification queue backlog
document_type: runbook
service:
  - order-service
  - notification-service
environment:
  - staging
  - production
version: 1.0.0
status: approved
tags:
  - rabbitmq
  - backlog
related_documents:
  - ARC-Q-001
  - RUN-ORD-002
informed_by:
  - SRC-RMQ-001
  - SRC-RMQ-002
  - SRC-RMQ-003
  - SRC-RMQ-004
  - SRC-RMQ-005
  - SRC-PROM-001
---

# Queue backlog troubleshooting

## Purpose

Explain **ready**, **unacknowledged**, and **dead-letter** states. Do not use a single “depth” number.

## Technical context

**Research:** Ready messages sit in the queue; unacked are delivered and not yet acked (`SRC-RMQ-001`, `SRC-RMQ-002`). Unacked do **not** count toward classic `x-max-length` (`SRC-RMQ-005`). Prefetch limits outstanding unacked per consumer (`SRC-RMQ-003`). DLX on nack-without-requeue, TTL, overflow, or delivery-limit (`SRC-RMQ-004`).

**Proposed:** `notifications.send` prefetch **20**; `orders.fulfillment` prefetch **50** (`ARC-ORD-001`, `ARC-NOT-001`).

## Capacity

Max in-flight ≈ `consumers × prefetch`. Throughput ≈ `consumers / handler_latency` if they ack. If consumers are connected but hung, **unacked → prefetch×consumers** and **ready** then grows. If consumers = 0, unacked ≈ 0 and ready grows.

## Diagnostic steps

1. Graph ready, unacked, DLQ, consumer count, ack rate **per queue**.
2. Compare notification vs fulfillment queues — they fail independently.
3. If unacked ≈ 20×notification replicas, suspect hung notification handlers.
4. If unacked ≈ 50×fulfillment replicas, suspect hung fulfillment handlers.
5. If DLQ dominates volume, treat poison/nacks separately from backlog.

## Interpretation

| ready | unacked | DLQ | consumers | Hypothesis |
|-------|---------|-----|-----------|------------|
| high | ~0 | ~0 | 0 | No consumers |
| high | ~prefetch×N | low | N>0 | Stuck processing |
| mid | low | high | N>0 | Rejects / poison |
| high | low | low | N>0 slow ack | Slow downstream |

## Safe troubleshooting

Do not purge ready queues without an Incident Commander. Restarting consumers is allowed for Sev-2 after recording unacked counts (`POL-SAFE-001`).
