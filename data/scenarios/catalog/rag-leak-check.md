# RAG leak check (evaluator-only, not ingested)

Date: 2026-12-16. Searched `data/documents/` for Stage 4 identifiers.

## Forbidden strings (must not appear in RAG docs)

| String | In `data/documents`? |
|--------|----------------------|
| IP-01-A … IP-01-E | No |
| IP-02, IP-03, IP-04, IP-05 as scenario IDs | No |
| EVD-IP-* | No |
| pay_etl | No |
| payment-service 1.18.0 / 1.12.4 / notification 2.4.1 | No |
| msg_prd_9f2a, msg_prd_41c0, msg_stg_7bb1 | No |
| determinable: false | No |
| Exact eval windows (e.g. 2026-11-04T14:02) | No |

## Allowed generic language (not a leak)

- How to diagnose pool vs server vs idle-in-transaction vs recycle (methods).
- Prefetch **20** (notifications) vs **50** (fulfillment) — architecture.
- 24h idempotency **simulation assumption**.
- Word “inconclusive” as a **policy outcome**, not as “the seeded IP-05 answer.”
- Historical PMs: disk full, routing typo, NAT 403, duplicate capture after **maintenance**, crash-loop consumers=0, metrics agent OOM.

## Verdict

**No leak of the nine ground-truth answers into the RAG tree.** Ground truth remains under `data/scenarios/ground_truth/`.
