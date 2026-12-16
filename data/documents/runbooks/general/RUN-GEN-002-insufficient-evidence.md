---
document_id: RUN-GEN-002
title: Insufficient, missing, or conflicting evidence
document_type: runbook
service:
  - payment-service
  - order-service
  - notification-service
environment:
  - staging
  - production
version: 1.0.0
status: approved
tags:
  - uncertainty
  - evidence
related_documents:
  - POL-EVD-001
  - POL-IR-001
informed_by:
  - SRC-SRE-007
  - SRC-PM-001
  - SRC-PM-002
  - SRC-PM-007
---

# Insufficient or conflicting evidence

## Purpose

Stop investigators from **inventing** a root cause when telemetry cannot support one.

## When to use

- Metric series **gap** for a dependency (`SRC-PM-007` analogue: missing lag/provider data).
- Health **liveness** green while **readiness** fails, or probes that do not exercise the resource (`SRC-PM-002`).
- Clock skew between logs and scrapes.
- Coarse rollups that can hide bursts (`SRC-PM-001`).
- Signals from the **wrong environment** or **non-overlapping time window**.
- Deploy records incomplete.

## Required output

State explicitly: **inconclusive / insufficient evidence**.

List:

1. Facts that *are* supported (e.g. user error rate).
2. Hypotheses that remain open.
3. Hypotheses **ruled out** with negative evidence.
4. What additional evidence would disambiguate.

Do **not** select a primary cause to make the report look complete.

## Next investigative steps (generic)

- Restore or fetch the missing scrape / provider export.
- Capture a high-resolution `pg_stat_activity` or pool snapshot.
- Align NTP and re-correlate traces.
- Confirm environment labels on every chart.
- Complete the change audit.

## Escalation

If user impact continues, mitigate symptomatically (scale, rollback **if** the change is evidenced) without claiming RCA. IC remains in command (`SRC-SRE-003`).
