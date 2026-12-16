---
document_id: ARC-EXT-001
title: External provider integrations
document_type: architecture
service:
  - payment-service
  - notification-service
environment:
  - staging
  - production
version: 0.1.0
status: approved
knowledge_class: proposed_simulation
tags:
  - payorbis
  - msggrid
related_documents:
  - ARC-PAY-001
  - ARC-NOT-001
informed_by:
  - SRC-STRIPE-001
  - SRC-STRIPE-002
  - SRC-STRIPE-003
  - SRC-OWASP-003
  - SRC-PM-004
---

# External providers

Both are **fictional**. Protocols copy industry practice, not real vendor APIs.

## PayOrbis (`Proposed`)

- Base URL prod: `https://api.payorbis.test/v1` (simulation host).
- Auth: `Authorization: Bearer` secret; log `payorbis_merchant_id` only.
- `POST /charges` with header `Idempotency-Key` (`SRC-STRIPE-002`).
- `GET /charges/{provider_request_id}` for reconciliation (`SRC-STRIPE-001` unknown outcomes).
- Responses: 200 captured, 402 declined, 401 bad key, 429 rate limit, 503 overloaded, empty close on timeout.

ShopSphere **does not** treat timeout as `failed`. Status `unknown` until GET confirms (`SRC-STRIPE-003`).

## MsgGrid (`Proposed`)

- `POST /v3/mail/send`
- API key header; `key_id` in ShopSphere logs.
- 202 accepted, 401 invalid/expired, 403 forbidden/wrong env key, 429.

Staging key IDs prefix `msg_stg_`; production `msg_prd_` (`Proposed`) so wrong-env deploys are visible in logs (`SRC-PM-004`).
