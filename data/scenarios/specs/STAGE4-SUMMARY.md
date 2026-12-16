# Stage 4 scenario specification summary

Human index of `../ground_truth/*.yaml`. Contains answers — **not RAG**.

## IDs

- `IP-01-A` … `IP-01-E` — five exclusive pool/server mechanisms
- `IP-02` — PayOrbis timeout / unknown / idempotency (24h is a **simulation assumption**)
- `IP-03` — notifications prefetch **20** × 3 replicas; fulfillment prefetch **50** (healthy)
- `IP-04` — rotation, cache 60s, 401 vs 403 vs 429, no secrets
- `IP-05` — inconclusive by design

Evidence IDs: `EVD-<scenario>-<KIND>-<nnn>`.

Informed by SRC-* listed in each YAML. ShopSphere numbers remain proposed simulation.
