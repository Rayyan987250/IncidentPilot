# ShopSphere simulation and evaluation (not RAG)

This tree is **out of band** for LlamaIndex ingestion. RAG corpora live only under `data/documents/`.

| Path | Role |
|------|------|
| `ground_truth/` | Stage 4 manifests: causes, expected conclusions, evidence IDs |
| `specs/` | Human-readable scenario specifications (contain answers — do not ingest) |
| `catalog/` | Coverage matrix for evaluators |
| `logs/`, `metrics/`, `health/`, `deployments/` | Telemetry **later** (empty in Stage 4) |

Do not copy primary causes into `data/documents/` runbooks or postmortems.
