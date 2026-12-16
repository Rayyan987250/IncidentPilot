---
document_id: RUN-ORD-002
title: RabbitMQ consumer failure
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
  - consumers
related_documents:
  - RUN-ORD-001
  - ARC-Q-001
informed_by:
  - SRC-RMQ-002
  - SRC-PROM-001
---

# Consumer failure troubleshooting

## Purpose

When messages stop completing: distinguish crash-loop (consumers 0), deadlock (consumers >0, ack rate 0), and slow downstream.

## Steps

1. Process count / `/health/live`.
2. Broker consumer count vs expected replicas.
3. Ack rate and `last_ack_age` (offline-processing metrics, `SRC-PROM-001`).
4. Handler logs for exceptions vs silence (silence + unacked ⇒ hung).
5. Follow `RUN-ORD-001` for ready/unacked/DLQ.

## Safe actions

Rolling restart of consumers. Do not auto-ack to “clear” a backlog (message loss).
