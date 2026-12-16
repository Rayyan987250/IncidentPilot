---
document_id: POL-SEC-001
title: Credential management policy
document_type: policy
environment: [staging, production]
version: 1.0.0
status: approved
informed_by: [SRC-OWASP-001, SRC-OWASP-002, SRC-PM-004, SRC-PM-005]
related_documents: [RUN-NOT-001, DEP-002]
---

# Credential management

Secrets live in the secrets store, never git (`SRC-OWASP-002`). Production and staging keys are distinct.

Rotation: (1) create, (2) deploy to the **intended environment**, (3) verify `key_id` on all consumers **and caches**, (4) revoke old (`SRC-OWASP-001`, `SRC-PM-004`, `SRC-PM-005`).

Human production secret reads are exceptional and audited.
