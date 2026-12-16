# Stage 6 Phase D — global telemetry validation
**Verdict: PASS**  
Ground-truth YAML and `data/documents/` were not modified. No new telemetry generated.
## 1. Evidence coverage
- Ground-truth IDs: **82**  
- Planned catalog IDs: **82**  
- Independent observation checks: **82/82**  
- Manifest entries: **82**
## 2. Manifest integrity
- Duplicate GT IDs: `none`  
- Duplicate manifest IDs: `none`  
- Missing vs GT: `none`  
- Extra vs GT: `none`  
- Missing files: `none`  
- Failed observations: `none`
Each ID was re-checked against file existence and observation predicates (not accepted from the 82/82 claim alone).
## 3. Nine cases
| Case | Window (GT) | Result |
|---|---|---|
| IP-01-A | 2026-11-04T14:02:00Z → 2026-11-04T14:47:00Z | pay-1 30 backends; cluster below 97 |
| IP-01-B | 2026-09-18T09:10:00Z → 2026-09-18T09:41:00Z | server ceiling + ETL; active plateau |
| IP-01-C | 2026-10-02T19:00:00Z → 2026-10-02T19:35:00Z | ILIKE + IO wait; deploy 1.18.0 |
| IP-01-D | 2026-08-21T11:15:00Z → 2026-08-21T12:10:00Z | idle-in-transaction rising; BEGIN |
| IP-01-E | 2026-07-11T03:00:00Z → 2026-07-11T06:30:00Z | jitter=0 recycle pulses |
| IP-02 | 2026-06-08T16:20:00Z → 2026-06-08T17:05:00Z | p99=10s unknown≠failed; same idempotency key |
| IP-03 | 2026-05-14T08:00:00Z → 2026-05-14T10:20:00Z | unacked=prefetch×consumers; fulfillment quiet |
| IP-04 | 2026-04-03T21:30:00Z → 2026-04-03T22:50:00Z | 401/403/429 semantics; staging 429 only |
| IP-05 | 2026-03-19T13:00:00Z → 2026-03-19T14:30:00Z | inconclusive; gaps + skew + mixed logs |
## 4. Pool / PostgreSQL
```json
{
  "snapshot_backends": 52,
  "usable_slots": 97,
  "by_application_name": {
    "pay-1": 30,
    "pay-2": 8,
    "pay-3": 7,
    "pay-4": 7
  },
  "pay-1_backends_eq_30": true,
  "cluster_below_usable": true
}
```
IP-01-B active unique values: `[28, 70]` (pre-ETL 28, then hold at 70 — plateau after the step).  
IP-01-D last idle-in-transaction gauge: `22`.  
Usable slots remain 97.
## 5. Queue arithmetic
IP-03 last unacked `60` = prefetch `20` × consumers `3`. No sample exceeded that cap. Fulfillment prefetch 50 throughout.
## 6. Payment / credentials
IP-02: timeout 10s, retries same key attempts 0–2, GET reconcile captured, failed counter 0, no circuit breaker.  
IP-04: create → put default → replica fill → revoke; 401 after revoke; 403 on not-1 staging key; 429 staging-only.
## 7. Time / correlation
Log timestamps stay inside GT windows except IP-05 documented off-window (pay-3 −5 min clock, staging 401 before 13:00Z). IP-05 PayOrbis scrape gap 13:20–13:50Z; PG samples ~60s. Trace IDs present on payment logs as UUIDs.
## 8. IP-05 uncertainty
```json
{
  "no_stable_pool_30": true,
  "provider_series_has_gap": true,
  "mixed_logs": true,
  "expected_outcome": "inconclusive"
}
```
No single source uniquely proves pool exhaustion or provider failure.
## 9. Security / leakage
- Telemetry EVD/scenario/secret hits: `none`  
- Forbidden infra in telemetry: `none`  
- RAG docs eval-ID hits: `none`  
- Registry excludes `data/scenarios`: `True`
## 10. Inconsistencies / warnings
- Errors: `none`  
- Warnings: ['planned-telemetry.yaml still lists generated: false (catalog plan, not a telemetry file defect)']
Phase B predicates `EVD-IP-01-B-NEG-004`, `EVD-IP-01-D-NEG-003`, `EVD-IP-01-E-NEG-004` were tautological `True` in the original validator; Phase D re-checked plateau, monotonic iit, and peak/trough independently.
## 11. Files created or modified this phase
- `data/scenarios/generators/validate_phase_d.py` (new)  
- `data/scenarios/catalog/phase-d-report.json` (new)  
- `data/scenarios/catalog/phase-d-report.md` (new)  
- `data/scenarios/generators/README.md` (Phase D command)  

Telemetry, ground truth, and Stage 5 documents were not rewritten.

**Stop. Stage 7 not started.**
