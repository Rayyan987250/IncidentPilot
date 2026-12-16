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
