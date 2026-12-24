# IncidentPilot remediation baseline

- Date: 2026-12-24
- Branch: `main`
- Commit: `692d2f6` Initial IncidentPilot lab
- Working tree: large uncommitted implementation already present; no user files were discarded
- Audit source: `docs/audits/incidentpilot-full-system-audit.md`

## Git

The repository has one commit. Later RAG, investigation, API, and console work is uncommitted. Remediation starts from that working tree.

## Quality checks

| Check | Result |
| --- | --- |
| `ruff check app tests` | All checks passed |
| `pytest tests/unit -q` | 115 passed, 69 warnings |
| `pytest tests/integration/test_rag_hybrid.py tests/integration/test_rag_phoenix.py tests/integration/test_dependencies.py` | 8 passed, 1 skipped (`test_dependencies` skips unless `RUN_INTEGRATION=1`) |
| `python -m app.rag.cli validate-index` | ok, version 1, fingerprint match |

Unsafe integration tests `test_rag_ingest.py` and `test_rag_schema.py` were not run.

## Runtime health

| Component | Result |
| --- | --- |
| FastAPI `:8000` `/health` | ok |
| `/health/dependencies` | postgres, ollama, phoenix ok |
| Console `:8080` | 200 |
| PostgreSQL `SELECT 1` | ok |
| pgvector | 1.0.0 |
| Active RAG index | version 1, 39 documents, 138 chunks, embeddinggemma 768, digest NULL |
| Ollama models | `qwen3:4b`, `embeddinggemma:latest` present |
| Phoenix `/healthz` | 200, server 23.0.0 |
| Phoenix OTLP `POST /v1/traces` | 401 Invalid token |
| Phoenix auth | enabled because container `PHOENIX_HOST=::` |

## Existing failures vs later regressions

Existing failures already known from the audit remain: heuristic-only planner, unused RAG context, lossy tools, keyword retrieval weakness, citation contract gap, Phoenix export failure, 422 contract mismatch, circular `app.tools` import.

No new failures were introduced during baseline.
