---
document_id: RUN-PAY-002
title: PayOrbis latency and timeout investigation
document_type: runbook
service:
  - payment-service
environment:
  - staging
  - production
version: 1.0.0
status: approved
tags:
  - payorbis
  - timeout
  - idempotency
related_documents:
  - ARC-EXT-001
  - ARC-PAY-001
  - RUN-PAY-003
informed_by:
  - SRC-STRIPE-001
  - SRC-STRIPE-002
  - SRC-STRIPE-003
  - SRC-PM-003
  - SRC-SRE-004
---

# PayOrbis latency and timeout investigation

## Purpose

Investigate slow or failing calls to the fictional PayOrbis processor **without** treating a client timeout as a confirmed failed charge.

## Scope

payment-service outbound HTTPS to PayOrbis. Circuit breakers are **not** in v1 (`ARC-EXT-001`).

## Symptoms

Checkout hanging near **10s**; `outcome=unknown`; rising `shopsphere_payorbis_unknown_outcomes_total`; PayOrbis p99 at the client timeout cap.

## Technical context

**Research:** After a network timeout the client may not know if the provider executed the request (`SRC-STRIPE-001`). Idempotent POST retries should reuse the same key (`SRC-STRIPE-002`). 5xx outcomes can be indeterminate (`SRC-STRIPE-003`). Retry storms can worsen a dependency (`SRC-PM-003`).

**Proposed simulation:** 10s timeout, max 2 retries, **24-hour idempotency window** (ShopSphere/PayOrbis assumption, not a real vendor SLA).

## Relevant logs

`idempotency_key`, `provider_request_id` (may be absent on hard timeout), `attempt`, `outcome`. Never log the bearer secret (`SRC-OWASP-004`).

## Diagnostic steps

1. Compare **client** latency to any **provider** latency you have. If provider series are missing, say so (`RUN-GEN-002`).
2. Confirm pool/DB are healthy (`RUN-PAY-001`) so you do not mis-blame Postgres.
3. Count retries per intent — should be ≤ 2.
4. For `unknown` intents, call reconcile GET (`POST /internal/payments/{id}/reconcile`) **before** minting a new idempotency key.
5. Split success vs error latency (`SRC-SRE-004`).

## Interpretation

| Finding | Meaning |
|---------|---------|
| Timeout at 10s, status `unknown` | Local deadline; capture **maybe** succeeded |
| Same key on retries | Correct; do not rotate the key |
| New key while first is unknown | **Duplicate capture risk** |
| Hundreds of retries | Client bug, not “normal backoff” |

## Safe troubleshooting

Do not refund or recapture until reconcile. Do not enable unbounded retries during the incident.

## Escalation

Provider liaison if PayOrbis status is degraded; Payments DRI if unknown rate exceeds error budget.

## Known limitations

ShopSphere has no circuit breaker metric. Absence of a breaker open signal is expected, not proof of health.
