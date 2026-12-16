# Queue and backlog research (IP-03)

Informed by: SRC-RMQ-001–005, SRC-KAFKA-001, SRC-KAFKA-002, SRC-PROM-001.

## Technology choice (**proposed, not approved**)

| Option | Fit for a 3-service e-commerce lab | Cost |
|--------|-----------------------------------|------|
| **RabbitMQ** | Classic work queue: orders → fulfillment/notifications. Ready / unacked / DLQ map cleanly to runbooks. | One extra *simulated* component in ShopSphere (not in IncidentPilot compose). |
| Kafka | Excellent at Cloudflare scale (SRC-KAFKA-002); lag, partitions, rebalances (SRC-KAFKA-001). | Extra concepts (offsets, consumer groups) without teaching benefit for IP-03. |
| Redis lists / in-process queues | Too little operational surface. | Against “realistic SRE docs.” |
| SQS | Realistic in AWS shops; diagnostics are AWS-specific. | Ties fiction to AWS. |

**Recommendation:** ShopSphere Order Service publishes to **RabbitMQ**; consumers in Order (and optionally Notification) use **manual ack**. IncidentPilot still does **not** run RabbitMQ.

## What RabbitMQ docs say (verified)

- **Ready** messages sit in the queue; **unacknowledged** are delivered but not acked. Unacked do **not** count toward classic queue `x-max-length` (SRC-RMQ-005). High unacked ⇒ consumers or prefetch, not necessarily “queue full.”
- **Prefetch / QoS (SRC-RMQ-002, SRC-RMQ-003):** limits outstanding unacked per consumer. `0` = unlimited (dangerous for memory). Prefetch 100–300 often cited for throughput; prefetch 1 is most conservative. Unlimited + auto-ack maximizes throughput and risk.
- **Ack:** auto-ack loses messages if the consumer dies mid-process; manual ack + crash ⇒ message redelivered.
- **DLX (SRC-RMQ-004):** dead-letter on nack-without-requeue, per-message TTL, queue length drop, or quorum delivery-limit. Entire queue expiry does **not** dead-letter contents.
- High unacked ⇒ broker memory growth (SRC-RMQ-001).

## Backlog interpretation

| Ready | Unacked | Consumers | Likely story |
|-------|---------|-----------|--------------|
| Rising | Low | 0 or crashing | Producer > consumer; consumers down |
| Stable/high | Rising | Present | Processing stuck; prefetch too high; no ack |
| Rising | Low | Present, slow ack rate | Throughput too low (CPU, downstream Payment/DB) |
| Low | Low | Present | Healthy or producer silent |

Offline-processing metrics (SRC-PROM-001): items in, in-progress, last processed time, optional heartbeat timestamp through the pipeline.

## Kafka analogue (not proposed for ShopSphere)

Cloudflare: consumers healthy iff they **commit offsets** while messages are produced; stuck consumers accumulate lag; restart can rebalance; a client bug waited forever on a revoked partition (SRC-KAFKA-001). Same *investigation idea*: distinguish “no producers” vs “consumers not making progress.”
