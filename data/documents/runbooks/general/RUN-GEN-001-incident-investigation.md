---
document_id: RUN-GEN-001
title: General incident investigation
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
  - incident-response
related_documents:
  - POL-IR-001
  - POL-EVD-001
  - RUN-GEN-002
informed_by:
  - SRC-SRE-003
  - SRC-SRE-004
  - SRC-SRE-007
---

# General incident investigation

## Purpose

Standard path for any ShopSphere Sev-1/2. Roles: Incident Commander, Operations, Communications (`SRC-SRE-003`).

## Steps

1. Declare early; capture start time UTC.
2. User-facing golden signals (`SRC-SRE-004`).
3. Walk evidence layers (`ARC-IP-MAP-001`): HTTP → service → DB/pool → queue → provider → change.
4. Open the **component** runbook; do not skip negative checks.
5. Write a working log: time, fact vs hypothesis (`POL-EVD-001`).
6. If layers conflict or data is missing → `RUN-GEN-002`.
7. Mitigate user impact first; deep RCA after.

## Safe troubleshooting

No production schema changes without IC. No unrestricted SQL from automation. Read-only diagnostics preferred.
