---
document_id: ARC-IP-MAP-001
title: Investigation evidence layers
document_type: architecture
service:
  - payment-service
  - order-service
  - notification-service
environment:
  - staging
  - production
version: 1.0.0
status: approved
knowledge_class: proposed_simulation
tags:
  - evidence
  - investigation
related_documents:
  - ARC-PAY-001
  - ARC-Q-001
  - ARC-OBS-001
  - RUN-GEN-001
  - POL-EVD-001
informed_by:
  - SRC-SRE-007
  - SRC-PG-003
  - SRC-RMQ-005
  - SRC-STRIPE-001
---

# Investigation evidence layers

This document describes **how ShopSphere telemetry is layered** so on-call engineers can compare signals. It does not describe any particular incident, evaluation case, or ground-truth cause.

Evaluation corpora and answers live **outside** this knowledge base (`data/scenarios/`, not ingested).

## Layers to compare

| Layer | Typical sources | Question it answers |
|-------|-----------------|---------------------|
| User-facing | HTTP histograms, checkout SLI | Is the customer hurting? (`SRC-SRE-007`) |
| Application pool | `shopsphere_db_pool_*` | Are we waiting inside the process? |
| Database | `pg_stat_activity` states (`SRC-PG-003`) | Are backends idle, active, or idle in transaction? |
| Provider | PayOrbis/MsgGrid client metrics | Is the dependency slow, 4xx, or unknown? |
| Queue | ready, unacked, DLQ (`SRC-RMQ-005`) | Where is work stuck? |
| Change | deploy and secret-audit records | What changed? |
| Health | `/health/live` vs `/health/ready` | Did the probe exercise the failing resource? |

If layers disagree, or a series is missing, record **insufficient evidence** rather than forcing a single cause (`POL-EVD-001`, `RUN-GEN-002`).
