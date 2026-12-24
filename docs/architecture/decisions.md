# Architecture decisions

## ADR-001 — PostgreSQL + pgvector as single store

Application state, telemetry, evidence, and vectors live in one PostgreSQL instance. Avoids operational split-brain between a vector DB and an OLTP DB during investigations.

## ADR-002 — One LlamaIndex Workflow

Investigation is a single orchestrated workflow with typed events, shared state, and bounded tool calls — not a swarm of autonomous agents.

## ADR-003 — Ollama on the host

Local inference stays on macOS. Compose only runs PostgreSQL and Phoenix. The API uses `localhost` unless `APP_IN_DOCKER=true`.

## ADR-004 — Drivers

- `asyncpg` for the FastAPI / SQLAlchemy async application path
- `psycopg` (v3) for Alembic and LlamaIndex `PGVectorStore` (sync)

These are complementary, not duplicate app stacks.

## ADR-005 — Python frontend (NiceGUI)

The stack table specifies a Python frontend. The Incident Console will be **NiceGUI**, talking to FastAPI over HTTP. Node/Next.js is not part of this project.

Phase 0 only documents `frontend/`. Do not scaffold the UI until that phase is requested.

## ADR-006 — Custom RAG persistence, Ollama embeddings

Index snapshots live in Alembic-owned `rag_*` tables. LlamaIndex must not auto-DDL them. Embeddings come from host Ollama `/api/embed` (EmbeddingGemma, 768, cosine). A failed document fails the candidate; the previous active snapshot stays serving until a validated candidate is activated.

## ADR-007 — Hybrid retrieval with RRF

Ordinary retrieval uses only the active snapshot. Dense (pgvector cosine) and keyword (`to_tsvector('simple')`) each return up to 20 candidates; Reciprocal Rank Fusion with `k=60` returns the top 10. Scores from the two branches are never added. Metadata filters are optional allowlisted fields; retrieval does not auto-narrow to one service. Sync SQLAlchemy/pgvector work runs in `asyncio.to_thread` so it does not block FastAPI.

## ADR-008 — NoOp rerank and structured knowledge context

Phase 6 uses `NoOpReranker` only. RRF/vector scores are not relevance thresholds. Context is a typed object with `[K#]` citations resolved in application code. Knowledge context is budgeted to 3,000 target / 4,000 max tokens (regex tokenizer) with a soft cap of four chunks per document. Retrieved text is untrusted and cannot authorize tools. `[K#]` is operational knowledge; `EVD-*` is telemetry.

## ADR-009 — RAG evaluation is measurement, not a gate

Retrieval/generation eval datasets live in `data/evaluation/` and must never be ingested. Metrics (P@K, R@K, MRR, nDCG, context P/R) are recorded per retrieval stage. RAGAS is optional LLM-as-judge and is not ground truth. The first baseline has **no** quality pass/fail threshold. ShopSphere `IP-*` ground truth remains a separate investigation suite.

## ADR-010 — Explicit RAG tracing

Phoenix `register(..., auto_instrument=False)` stays. LlamaIndex OpenInference is enabled once, with inputs/outputs hidden. RAG stages emit manual OTel spans (`rag.retrieve`, `rag.embed_query`, `rag.dense_search`, `rag.keyword_search`, `rag.rrf_fusion`, `rag.rerank`, `rag.relevance_filter`, `rag.context_assembly`, `rag.citation_validation`, `rag.ingest`). Logs and span attributes use IDs, counts, and redacted previews — never credentials, `.env`, raw queries as attributes, or full chunk text. No Prometheus container.

## ADR-011 — Read-only diagnostic tools and evidence ledger

Phase 9 exposes allowlisted, typed, read-only adapters over `data/scenarios/` telemetry. Tools never execute SQL or shell, never read ground truth, and never invent missing files (`unknown`). Direct observations come from telemetry; derived summaries are labeled; interpretations cannot be stored as evidence. `[K#]` remains knowledge; `EVD-TOOL-*` is diagnostic evidence.

## ADR-012 — Single investigation workflow with validated reports

Investigation is one LlamaIndex `Workflow` (`InvestigationWorkflow`): intake, RAG (fail closed to tools), Qwen3 planning, allowlisted tool rounds, hypotheses, then a structured `IncidentReport`. Diagnostic rounds cap at three; invalid tool names and SQL/shell arguments are dropped. If Qwen3 is unavailable or returns invalid JSON, a labeled heuristic fallback may run. Reports cannot cite unknown `[K#]` or `EVD-*` IDs, cannot confirm RCA without evidence, and cannot recommend production remediation. RAG failure yields `knowledge_status=retrieval_failed` and does not invent chunks.

## ADR-013 — Investigation eval scores ground truth offline

Phase 11 scores IP-01-A…IP-05 against `data/scenarios/ground_truth/` in the evaluator process only. Ground truth is never ingested, never passed to tools, and never copied into reports (`EVD-IP-*` is a hard fail). The first investigation baseline has **no** quality threshold.

## ADR-014 — FastAPI investigation API and NiceGUI console

Operators start investigations with `POST /v1/investigations`. The console is NiceGUI on port 8080 and talks to FastAPI over HTTP. RAG failures on the API path fall back to tools. The UI labels facts vs hypotheses and does not load ground truth or execute remediation.
