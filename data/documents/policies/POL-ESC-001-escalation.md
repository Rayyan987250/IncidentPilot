---
document_id: POL-ESC-001
title: Incident escalation policy
document_type: policy
environment: [production]
version: 1.0.0
status: approved
informed_by: [SRC-SRE-003]
related_documents: [POL-IR-001, POL-SEV-001]
---

# Escalation

Page the service owner if Sev-1 lasts 15 minutes without a working mitigation. Escalate to platform if more than two services are involved. Escalate to an executive comms path if checkout is down 30 minutes.

If evidence is conflicting, escalate **with** `RUN-GEN-002` output — do not wait for a fake RCA.
