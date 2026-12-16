# IncidentPilot — agent rules

Future Cursor agents MUST follow these rules.

1. Use Python 3.11+ as the project interpreter. Never use macOS system Python.
2. Use `uv` for dependency and virtual environment management.
3. Use this project's virtual environment (`backend/.venv`). Never install project packages globally.
4. Use LlamaIndex for RAG and workflow orchestration.
5. Use one orchestrated LlamaIndex Workflow. Do not introduce LangGraph or multi-agent swarms.
6. Use PostgreSQL + pgvector as the single storage and vector solution. Do not introduce Qdrant or additional vector databases.
7. Use Ollama for local inference by default. Keep chat and embedding model names configurable. Never mix incompatible embedding models or dimensions in the same index.
8. Use typed Pydantic schemas for API and domain objects.
9. Use SQLAlchemy 2.x and Alembic for persistence and migrations.
10. Write tests for new functionality.
11. Preserve evidence IDs and source provenance end to end.
12. Distinguish observed facts from hypotheses in reports and intermediate state.
13. Never invent logs, metrics, or deployment records.
14. Never expose unrestricted SQL or shell execution to the LLM.
15. Keep diagnostic tools read-only.
16. Never execute production remediation.
17. Use bounded tool calls and controlled retries.
18. Document important architectural decisions in `docs/architecture/`.
19. Do not introduce unnecessary infrastructure (no Redis, Celery, Kubernetes, or extra microservices in the MVP).
20. Do not implement future roadmap phases without explicit instruction.

## Bootstrap vs later phases

Phase 0 (this repository foundation) covers environment, dependencies, FastAPI health, PostgreSQL, Phoenix, tests, and docs.

Do **not** implement unless explicitly asked:

- Synthetic incident scenarios
- Full log or document ingestion
- Hybrid retrieval pipeline
- Diagnostic tools
- Agentic investigation workflow
- Root-cause analysis
- Incident report generation
- Frontend dashboard

## Stack lock

- Backend: FastAPI, Pydantic, SQLAlchemy 2.x, Alembic, asyncpg (app), psycopg (Alembic / LlamaIndex vector store)
- Frontend: NiceGUI (Python). Do not use Next.js/React.
- Orchestration: LlamaIndex Workflows
- Observability: Arize Phoenix + OpenTelemetry + OpenInference
- Evaluation: Ragas + Pytest
- Quality: Ruff
- Containers: Docker Compose for PostgreSQL and Phoenix only. Ollama stays on the Mac host.
