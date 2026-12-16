# ShopSphere telemetry generators

Deterministic. Seed: `shopsphere-stage6`.

Writes only under `data/scenarios/{logs,metrics,health,deployments}/`.
Does not ingest into RAG (`data/documents/`).
Does not modify ground-truth YAML.

## IP-01-A pool accounting correction (telemetry only)

Ground-truth YAML is unchanged. Generated series use:

- `pool_size=20`, `max_overflow=10` (max 30 checkouts **per replica**).
- Distinct gauges: `idle`, `checked_out` (from the persistent pool), `overflow`, `pending` (waiters; **not** PostgreSQL backends).
- PostgreSQL backends for a replica = `idle + checked_out + overflow`.
- Four replicas at 30 backends each would be 120 sessions, exceeding `max_connections=100`. That would also exhaust the **server**, so it is **not** generated.
- IP-01-A saturates **pay-1 only** (20 checked_out + 10 overflow + pending waiters). pay-2..pay-4 stay modest. Cluster backends stay ~50, well below 97 usable slots.

```bash
cd data/scenarios/generators
python3 generate_ip01.py      # Phase B — do not re-run after approval
python3 generate_ip02_05.py   # Phase C
python3 validate_ip02_05.py   # 82 IDs combined
python3 validate_phase_d.py   # Phase D global validation (no telemetry writes)
```
