# IncidentPilot

Agentic SRE incident investigation assistant (portfolio / lab). Phase 0 bootstrap only.

It will investigate **simulated** incidents for a fictional e-commerce platform (Payment, Order, Notification services) using RAG, a single LlamaIndex Workflow, read-only tools, and evidence-backed reports.

## Quick start

```bash
cd ~/Projects/IncidentPilot
docker compose up -d
cd backend && uv sync --group dev
uv run uvicorn app.main:app --reload --port 8000
```

- API health: http://localhost:8000/health
- Phoenix: http://localhost:6006
- Docs: `docs/setup/environment.md`

## Stack

Python 3.11 · uv · FastAPI · NiceGUI (console, later) · LlamaIndex · PostgreSQL/pgvector · Ollama · Phoenix · Ragas · Pytest · Ruff · Docker Compose

## Status

Bootstrap (Phase 0). Investigation workflow, ingestion, tools, and UI are not implemented yet.

Configured chat/embed models (`qwen3:4b`, `embeddinggemma`) may need an approved `ollama pull` if they are not already on the machine.
