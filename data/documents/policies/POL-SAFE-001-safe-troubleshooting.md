---
document_id: POL-SAFE-001
title: Safe troubleshooting policy
document_type: policy
environment: [production]
version: 1.0.0
status: approved
informed_by: [SRC-SRE-003]
related_documents: [POL-IR-001]
---

# Safe troubleshooting

Production changes during an incident require IC approval except established runbook restarts.

Forbidden: dropping queues without snapshot, disabling auth, raising `max_connections` as a panic first step, logging secrets, unrestricted shell/SQL from the investigator LLM (IncidentPilot constraint; humans still follow least privilege).

Prefer rollbacks of the last evidenced change over novel config.
