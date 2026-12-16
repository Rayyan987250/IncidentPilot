---
document_id: CO-OVERVIEW-001
title: ShopSphere company and platform overview
document_type: company
service: []
environment:
  - staging
  - production
version: 0.1.0
status: approved
knowledge_class: proposed_simulation
tags:
  - company
  - inventory
related_documents:
  - CO-INV-001
  - CO-DEP-001
  - ARC-SYS-001
informed_by:
  - SRC-SRE-004
  - SRC-SRE-005
---

# ShopSphere overview

ShopSphere sells physical goods online. Reliability goal (`Proposed`, informed by `SRC-SRE-005`): **99.9%** successful checkout completions per 30-day window in production (error budget 0.1%). 100% is rejected as a target (`Research`: `SRC-SRE-005`).

## User journeys (`Proposed`)

1. **Checkout:** create order draft → authorize payment → confirm order → enqueue notifications.
2. **Fulfillment (out of incident scope v1):** warehouse systems are not simulated; Order Service stores `fulfillment_status` only.
3. **Notification:** email/SMS after `order.confirmed` or `payment.failed`.

## Ownership (`Proposed`)

| Team | Services |
|------|----------|
| Payments | payment-service, PayOrbis integration, `shopsphere_payments` |
| Commerce | order-service, RabbitMQ topology |
| Messaging | notification-service, MsgGrid integration |

Incident response roles follow Google’s IC / OL / CL split when a Sev-1 is declared (`Research`: `SRC-SRE-003`) — policy document later.
