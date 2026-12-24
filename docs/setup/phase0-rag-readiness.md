# Phase 0 — RAG implementation readiness

Date: 2026-12-24. Audit and live checks only. No schema, ingest, or application code changes.

## 1. Environment verification

| Check | Result |
|-------|--------|
| Python | 3.11.18 via `backend/.venv` |
| `uv` project | `backend/pyproject.toml` + `backend/uv.lock` |
| FastAPI | App factory + `/health`, `/health/dependencies` |
| PostgreSQL | `incidentpilot-postgres` healthy, **16.16** |
| pgvector | Extension **1.0.0** (`CREATE EXTENSION` via init.sql + Alembic `0001`) |
| Alembic | `0001_enable_pgvector` **head**. Public tables: `alembic_version` only |
| Phoenix | `incidentpilot-phoenix` healthy, `/healthz` HTTP 200 |
| Ollama binary | `/usr/local/bin/ollama` |
| Ollama HTTP | `http://localhost:11434` reachable for embedding probe |
| Compose extras | None beyond Postgres + Phoenix |

Secrets and `.env` contents are not recorded here.

## 2. Ollama models (no pulls)

| Name | Digest (prefix) | Role |
|------|-----------------|------|
| `qwen3:4b` | `359d7dd4bcdab3d8` | Configured chat (`OLLAMA_CHAT_MODEL`) |
| `embeddinggemma:latest` | `85462619ee721b46` | Configured embed (`OLLAMA_EMBED_MODEL=embeddinggemma`) |
| `gemma3:4b` | `68ceab7e468a31c9` | Installed; **not** used for RAG embeddings |
| `nomic-embed-text:latest` | `0a109f422b47e3a3` | Installed; **must not** mix into the EmbeddingGemma index |

## 3. Embedding dimension and configuration record

**Measured, not guessed.**

| Field | Value |
|-------|--------|
| Provider | Ollama |
| Requested model ID | `embeddinggemma` (resolves to `embeddinggemma:latest`) |
| `ollama show` architecture | gemma3, 307.58M, BF16, embedding capability |
| `ollama show` embedding length | 768 |
| **Live `/api/embed` dimension** | **768** |
| Probe input | `IncidentPilot dimension probe` |
| Vector count returned | 1 |
| All finite | true |
| Chat model embedding length (Qwen3, do not use for RAG vectors) | 2560 |

**Phase 3 physical column:** `vector(768)` for cosine distance. Do not store Qwen3 or nomic-embed-text vectors in this index.

Fingerprint inputs for later `rag_index_versions` (not yet persisted):

- provider: `ollama`
- model: `embeddinggemma`
- digest prefix: `85462619ee721b46`
- dimension: `768`
- distance: cosine (approved)
- FTS config: `simple` (approved)

## 4. Dependency compatibility

Locked versions in `backend/uv.lock` (no reinstall this phase):

| Package | Locked |
|---------|--------|
| llama-index-core | 0.12.52.post1 |
| llama-index-embeddings-ollama | 0.6.0 |
| llama-index-llms-ollama | 0.6.2 |
| llama-index-readers-file | 0.4.11 |
| llama-index-vector-stores-postgres | 0.5.5 |
| llama-index-workflows | 1.3.0 (transitive) |
| pgvector (Python) | 0.3.6 |
| sqlalchemy | 2.0.59 |
| alembic | 1.20.1 |
| asyncpg | 0.31.0 |
| psycopg | 3.3.10 |
| fastapi | 0.121.3 |
| pydantic | 2.14.4 |
| arize-phoenix | 11.34.0 |
| openinference-instrumentation-llama-index | 4.7.14 |
| ragas | 0.3.9 |

**Compatibility notes**

- `llama-index-vector-stores-postgres` 0.5.5 depends on **`psycopg2-binary`** and historically manages its own tables. Approved design: **Alembic owns `rag_*` tables**; use a **custom persistence adapter**. Do not let LlamaIndex auto-DDL.
- ADR-004 `psycopg` v3 remains the project sync driver for Alembic.
- Phoenix `configure_phoenix` still uses `auto_instrument=False` — RAG traces are **not** live until Phase 8.
- `langchain-community` remains unused in app code; leave until Ragas integration (Phase 7).

## 5. Corpus registry

| Check | Result |
|-------|--------|
| Registry documents | **39 / 39 unique IDs** |
| All paths under `data/documents/` | yes |
| Missing files | none |
| Duplicates | none |
| `exclude_from_rag` | `data/scenarios` |
| Extra Markdown on disk not in registry | `README.md`, `catalog/documentation-coverage.md`, `catalog/scenario-document-mapping.md` — **must not ingest** |

## 6. Tests and CI

| Check | Result |
|-------|--------|
| `uv run pytest tests/unit -q` | **3 passed** |
| `uv run ruff check app tests` | **All checks passed** |
| CI | `.github/workflows/ci.yml`: uv 3.11, frozen sync, Ruff, unit tests only |

## 7. Reuse vs missing (implementation, not this phase)

**Reuse:** `Settings` (Ollama/DB/Phoenix), dual DB URLs, empty `app/rag/{ingestion,retrieval}`, `IncidentPilotError`, Phoenix register hook, document registry JSON.

**Missing:** all RAG modules, `rag_*` schema, CLI, hybrid retrieval, evaluation datasets.

## 8. Readiness checklist

| Gate | Status |
|------|--------|
| Python 3.11 venv | pass |
| Postgres 16 + pgvector | pass |
| Alembic head, no RAG tables yet | pass (expected) |
| Phoenix up | pass |
| Qwen3 + EmbeddingGemma installed | pass |
| Embedding dim **768** measured | pass |
| Registry 39 files present | pass |
| Unit tests + Ruff | pass |
| No nomic/Qwen vectors in RAG plan | recorded |
| LlamaIndex PG store vs Alembic | conflict noted; adapter required in Phase 3–4 |

**Phase 0 completion gate:** environment and compatibility verified. Embedding dimension is **768**.

**Not done (correctly deferred):** migrations, ingestion, package installs, model pulls, application RAG code.

**Next (requires explicit approval):** Phase 1 — RAG contracts and registry.
