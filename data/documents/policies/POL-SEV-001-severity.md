---
document_id: POL-SEV-001
title: Severity classification
document_type: policy
environment: [production]
version: 1.0.0
status: approved
informed_by: [SRC-SRE-005]
related_documents: [POL-IR-001]
---

# Severity

| Sev | User impact (`Proposed`) |
|-----|--------------------------|
| 1 | Checkout broken for a material fraction of users; error budget burning rapidly |
| 2 | Notifications delayed or a non-checkout path degraded |
| 3 | Internal-only, no customer SLI miss |
| 4 | Cosmetic |

Severity is based on **customer pain**, not on which component looks interesting (`SRC-SRE-005` user-happiness framing).
