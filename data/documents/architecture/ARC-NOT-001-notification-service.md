---
document_id: ARC-NOT-001
title: Notification Service architecture
document_type: architecture
service:
  - notification-service
environment:
  - staging
  - production
version: 0.1.0
status: approved
knowledge_class: proposed_simulation
tags:
  - notification
  - credentials
  - msggrid
related_documents:
  - ARC-Q-001
  - ARC-EXT-001
  - ARC-OBS-001
informed_by:
  - SRC-OWASP-001
  - SRC-OWASP-004
  - SRC-PM-004
  - SRC-PM-005
  - SRC-RMQ-002
  - SRC-RMQ-004
---

# Notification Service

## Responsibility (`Proposed`)

Consume `notifications.send` messages and deliver email/SMS via MsgGrid. Persist delivery attempts. Never block checkout.

## Credential model (`Proposed`, OWASP-informed)

| Field | In logs | In secrets store |
|-------|---------|------------------|
| `key_id` | yes | yes |
| `secret` | **never** | yes |
| `environment` | yes (`staging`/`production`) | yes |
| `not_after` | yes (expiry) | yes |
| `scopes` | yes | yes |

Load path (`Proposed`): secrets API → **in-memory cache 60s**. Rotation playbook: (1) create new key, (2) deploy secret to **correct `APP_ENV`**, (3) confirm logs show new `key_id` on production replicas, (4) invalidate cache or wait TTL, (5) revoke old key (`SRC-PM-004`, `SRC-PM-005`, `SRC-OWASP-001`).

HTTP 401 from MsgGrid → `auth_failure`; nack **without requeue** after 3 attempts → DLQ (`SRC-RMQ-004`). HTTP 429 → requeue with delay (simulated as requeue). HTTP 403 → config/scope, not expiry.

## Consumers (`Proposed`)

Prefetch 20, manual ack. Two replicas in prod. If consumers die, **ready** count rises, **unacked** stays low. If they hang without ack, **unacked** rises (`SRC-RMQ-001`, `SRC-RMQ-005`).
