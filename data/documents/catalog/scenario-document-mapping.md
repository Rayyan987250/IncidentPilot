---
document_id: CAT-MAP-001
title: Scenario family to knowledge-base mapping
document_type: catalog
version: 1.0.0
status: approved
---

# Scenario family → documents

Maps **investigation themes** to RAG documents. Does **not** list evaluation variant IDs, causes, or timelines.

| Theme | Runbooks | Architecture | Policies | Historical PMs (different plots) | Deploy |
|-------|----------|--------------|----------|----------------------------------|--------|
| Payment connectivity | RUN-PAY-001, RUN-PAY-003, RUN-GEN-001 | ARC-PAY-001, ARC-DB-001 | POL-EVD-001 | PM-PAY-2024-06-18 (disk, not pool) | DEP-003 |
| Payment provider | RUN-PAY-002, RUN-PAY-003 | ARC-EXT-001 | POL-EVD-001 | PM-PAY-2025-03-02 (duplicate capture / new keys) | DEP-002 |
| Queues / consumers | RUN-ORD-001, RUN-ORD-002 | ARC-Q-001, ARC-ORD-001, ARC-NOT-001 | POL-SAFE-001 | PM-ORD-2025-01-09 (routing typo); PM-NOT-2025-04-18 (crash-loop, consumers=0) | DEP-001 |
| Notification auth | RUN-NOT-001 | ARC-NOT-001, ARC-EXT-001 | POL-SEC-001 | PM-NOT-2024-08-12 (IP allowlist 403, same key_id) | DEP-002, DEP-004 |
| Uncertainty | RUN-GEN-002, RUN-GEN-001 | ARC-IP-MAP-001, ARC-OBS-001 | POL-EVD-001, POL-IR-001, POL-ESC-001 | PM-PLT-2024-09-30 (missing metrics, false payment blame) | DEP-002 |

Shared: CO-OVERVIEW-001, CO-INV-001, CO-DEP-001, CO-CFG-001, POL-SEV-001, POL-LOG-001.
