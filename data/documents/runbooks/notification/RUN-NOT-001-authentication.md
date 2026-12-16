---
document_id: RUN-NOT-001
title: Notification provider authentication troubleshooting
document_type: runbook
service:
  - notification-service
environment:
  - staging
  - production
version: 1.0.0
status: approved
tags:
  - credentials
  - msggrid
related_documents:
  - ARC-NOT-001
  - POL-SEC-001
  - ARC-EXT-001
informed_by:
  - SRC-OWASP-001
  - SRC-OWASP-003
  - SRC-OWASP-004
  - SRC-PM-004
  - SRC-PM-005
---

# Notification authentication troubleshooting

## Purpose

Diagnose MsgGrid delivery failures related to **API keys**, environments, and caches. Never print secrets.

## HTTP classes (`Research` + proposed)

| Code | Meaning | Typical ShopSphere handling |
|------|---------|------------------------------|
| 401 | Unauthenticated — missing, invalid, or **revoked** key (`SRC-OWASP-003`) | After retries, nack to DLQ |
| 403 | Identity known but not allowed (wrong env key, scope, IP allowlist) | Config, not “expiry” |
| 429 | Rate limit | Requeue; not a credential bug |

## Technical context

**Proposed:** in-memory secret cache TTL **60s**; staging keys `msg_stg_*`; production `msg_prd_*`. Rotation: create new → deploy to **matching `APP_ENV`** → confirm `key_id` on **all** prod replicas → wait/invalidate cache → revoke old (`SRC-PM-004`, `SRC-PM-005`, `SRC-OWASP-001`).

## Diagnostic steps

1. Count `shopsphere_msggrid_requests_total` by `code` **and** `env`.
2. Compare `key_id` in logs across replicas (`shopsphere_secret_key_info`).
3. Secrets audit: which slot was written (`production` vs default).
4. Cache age vs revoke timestamp — replicas may disagree for up to TTL.
5. Ignore 429s on **staging** when investigating production unless they share identity.

## Safe troubleshooting

Do not paste key material into tickets or chat. Restore service by fixing **slot + restart**, not by logging the secret. Dual-run old+new until prod logs show the new `key_id`.

## Known limitations

MsgGrid HTTP 401 does not tell you *why* (expired vs revoked vs typo). Use `key_id` and audit, not the secret.
