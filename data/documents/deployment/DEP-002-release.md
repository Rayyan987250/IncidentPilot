---
document_id: DEP-002
title: Release and rollback procedures
document_type: deployment
environment: [staging, production]
version: 1.0.0
status: approved
related_documents: [POL-SAFE-001, POL-SEC-001]
informed_by: [SRC-PM-004]
---

# Releases

Staging first. Production rolling, one replica at a time. Config including `APP_ENV` and secret slot must be explicit (`SRC-PM-004` principle). Rollback: previous artifact + previous config; verify `/health/ready`. Record `started_at` and `finished_at` on every deploy (incomplete records are a telemetry defect, not a reason to guess).
