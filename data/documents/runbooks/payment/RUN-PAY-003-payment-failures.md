---
document_id: RUN-PAY-003
title: Payment processing failure investigation
document_type: runbook
service:
  - payment-service
environment:
  - staging
  - production
version: 1.0.0
status: approved
tags:
  - payment
related_documents:
  - RUN-PAY-001
  - RUN-PAY-002
  - RUN-GEN-001
informed_by:
  - SRC-SRE-004
---

# Payment processing failure investigation

## Purpose

Triage **any** payment-path failure: classify into database/pool, provider, application bug, or insufficient data.

## Diagnostic steps

1. User-facing SLI (errors, latency) — fact.
2. Run `RUN-PAY-001` checks (pool vs Postgres).
3. Run `RUN-PAY-002` checks (PayOrbis, unknown vs failed).
4. Recent deploys (`DEP-002`).
5. If signals conflict or series are missing → `RUN-GEN-002`. Do **not** pick a favorite.

## Possible causes

Application defect, config, pool, Postgres, PayOrbis, or unknown. Each needs **positive** evidence plus **negative** evidence against the others (`POL-EVD-001`).
