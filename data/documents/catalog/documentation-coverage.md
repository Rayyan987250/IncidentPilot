---
document_id: CAT-COV-001
title: Knowledge-base coverage
document_type: catalog
version: 1.0.0
status: approved
---

# Coverage (RAG corpus)

| Need | Documents | Gap |
|------|-----------|-----|
| Company/foundation | CO-* | none |
| Architecture | ARC-SYS/PAY/ORD/NOT/DB/Q/EXT/OBS/IP-MAP | none |
| Payment DB methods | RUN-PAY-001 | none |
| Provider unknown/idempotency | RUN-PAY-002, ARC-EXT-001 | none |
| Queues ready/unacked/DLQ + prefetch 20 vs 50 | RUN-ORD-001 | none |
| Credentials 401/403/429 + rotation | RUN-NOT-001, POL-SEC-001 | none |
| Inconclusive investigations | RUN-GEN-002, POL-EVD-001 | none |
| IR / severity / escalation / safe debug | POL-* | none |
| Deploy/health/rollback | DEP-001–005 | none |
| Historical learning | 6 postmortems with **different** plots | none |

Evaluation answers and evidence IDs are **not** in this tree. Planned telemetry: `data/scenarios/catalog/planned-telemetry.yaml`.
