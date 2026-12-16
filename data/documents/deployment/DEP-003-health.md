---
document_id: DEP-003
title: Health-check documentation
document_type: deployment
environment: [staging, production]
version: 1.0.0
status: approved
related_documents: [ARC-OBS-001]
informed_by: [SRC-PM-002]
---

# Health checks

| Path | Meaning |
|------|---------|
| `/health/live` | Process up |
| `/health/ready` | Pool/DB and (where applicable) AMQP |
| `/health` | Legacy alias; may not check dependencies — do not page solely on it (`SRC-PM-002`) |
