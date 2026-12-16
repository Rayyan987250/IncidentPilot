---
document_id: POL-LOG-001
title: Logging and monitoring policy
document_type: policy
environment: [staging, production]
version: 1.0.0
status: approved
informed_by: [SRC-SRE-004, SRC-PROM-001, SRC-PROM-002, SRC-OWASP-004]
related_documents: [ARC-OBS-001]
---

# Logging and monitoring

Services emit JSON logs with `trace_id`. Auth success/failure is logged **without** secrets (`SRC-OWASP-004`).

Metrics follow Prometheus naming. Page on **symptoms** (latency, errors) not every causal gauge (`SRC-PROM-002`). Instrument online (RED) and offline (in/out/last success) paths (`SRC-PROM-001`). Cardinality stays bounded (`SRC-PROM-003`).
