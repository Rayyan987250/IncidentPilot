# Stage 4 coverage matrix

**Not for RAG ingestion.** Architecture docs remain `status: draft`. Telemetry files are planned, not generated.

Legend: Y = specified in ground truth and can be emitted later without contradicting ARC-*.

| Scenario | Primary cause | App pool | pg_stat_activity | Ready vs live | PayOrbis | RMQ ready | RMQ unacked | DLQ | key_id / 401/403/429 | Deploy | Expected eval |
|----------|---------------|----------|------------------|---------------|----------|-----------|-------------|-----|----------------------|--------|---------------|
| IP-01-A | App QueuePool full | Y at 30 | Y backends mid, not 97 | ready fails | healthy (neg) | n/a quiet | quiet | quiet | n/a | none required | confirmed app pool |
| IP-01-B | Server slots | Y timeouts | Y ~97 + pay_etl | ready fails | healthy | quiet | quiet | quiet | n/a | ETL running | confirmed server |
| IP-01-C | Slow SQL | Y | Y active+query text | ready fails | healthy | quiet | quiet | quiet | n/a | 1.18.0 | confirmed slow query |
| IP-01-D | idle in txn | Y | Y idle in transaction | mixed | maybe slow (neg as primary) | quiet | quiet | quiet | n/a | webhook bug | confirmed leak |
| IP-01-E | Recycle herd | Y pulses | Y pulses ~900s | intermittent | healthy | quiet | quiet | quiet | n/a | 1.12.4 jitter=0 | confirmed recycle |
| IP-02 | Provider timeout | healthy (neg) | healthy (neg) | payment ready OK | Y unknown + same key | quiet | quiet | quiet | n/a | none | confirmed unknown outcome |
| IP-03 | Stuck notif consumers | quiet | quiet | live OK | n/a | Y high | Y ~60 (3×20) | Y small | maybe slow MsgGrid | 2.4.1 | confirmed unacked stall |
| IP-04 | Rotation split-brain | quiet | quiet | n/a | n/a | maybe | maybe | Y from nacks | Y 401/403; 429 staging only | secret put wrong env | confirmed credentials |
| IP-05 | None | coarse/ambiguous | 60s only | split live/ready | **series gap** | slight/gap | gap | n/a | staging off-window | incomplete | **inconclusive** |

## Distinguishability (IP-01)

Each variant includes **negative evidence** for the other four mechanisms (see YAML `negative_evidence.rules_out`).

## RAG isolation

Ground truth and this matrix live under `data/scenarios/`. Do not copy causes into `data/documents/`.
