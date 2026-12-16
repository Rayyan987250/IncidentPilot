---
document_id: POL-EVD-001
title: Evidence collection policy
document_type: policy
environment: [staging, production]
version: 1.0.0
status: approved
informed_by: [SRC-SRE-007, SRC-OWASP-004]
related_documents: [RUN-GEN-002, POL-LOG-001]
---

# Evidence collection

Every investigation entry is **fact** or **hypothesis** — never mixed in one sentence.

Facts require: system, time (UTC), observer, artifact. Hypotheses require: what would confirm **and** what would refute.

Missing series, conflicting clocks, or wrong-environment charts are recorded as **telemetry defects**, not as proof of a component (`SRC-SRE-007`).

Do not store secrets in evidence packs (`SRC-OWASP-004`). Preserve evidence IDs when tooling exists.

If disambiguation is impossible in the time available, the official RCA status is **inconclusive**.
