---
document_id: DEP-001
title: ShopSphere deployment architecture
document_type: deployment
environment: [staging, production]
version: 1.0.0
status: approved
related_documents: [CO-INV-001, ARC-SYS-001]
informed_by: []
---

# Deployment architecture

**Proposed:** each service is a VM/process replica group (not Kubernetes). Staging and production are separate RabbitMQ vhosts and secret slots. IncidentPilot is not in this topology.
