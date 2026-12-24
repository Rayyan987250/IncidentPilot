# IncidentPilot

IncidentPilot is a lab SRE investigation assistant for the fictional **ShopSphere** platform. It investigates simulated Payment, Order, and Notification incidents by combining operational documents, synthetic telemetry, and read-only diagnostic tools.

The system is built to answer three separate questions:

1. What does the architecture and runbook documentation say should happen?
2. What does the telemetry actually show?
3. What remains unknown?

It does **not** execute production remediation, unrestricted SQL, or shell commands.

## What this repository contains

This repository is a modular monolith:

- **FastAPI** accepts investigation requests and returns typed results.
- **One LlamaIndex Workflow** orchestrates intake, retrieval, planning, tool execution, and report validation.
- **Qwen3** (`qwen3:4b` by default) proposes hypotheses and diagnostic checks. Application code validates those proposals before any tool runs.
- **Hybrid RAG** retrieves ShopSphere documents from PostgreSQL + pgvector and PostgreSQL full-text search.
- **Ten read-only tools** read synthetic logs, metrics, health probes, deployments, and database snapshots.
- **NiceGUI console** lets an operator start an investigation and inspect evidence, citations, and limitations.
- **Phoenix + OpenTelemetry** records investigation and retrieval traces.

Ground-truth answers live in `data/scenarios/ground_truth/` and are used only by the offline evaluator. They are never ingested into RAG and never passed to the live investigation workflow.

## How an investigation works

```text
Operator / API request
        │
        ▼
Validate incident, service, environment, and time window
        │
        ▼
Retrieve operational knowledge  →  [K1], [K2], ...
        │
        ▼
Qwen3 proposes hypotheses and allowlisted checks
        │
        ▼
Application validates tool name, arguments, window, and cap
        │
        ▼
Read-only tools collect telemetry  →  EVD-TOOL-* 
        │
        ▼
Evidence ledger + hypothesis update + bounded extra rounds
        │
        ▼
Validated report: facts, hypotheses, citations, limitations
```

Knowledge citations (`[K#]`) explain expected behavior. Telemetry evidence (`EVD-TOOL-*`) is what can support or weaken a live incident conclusion. Retrieved documents are never treated as proof that an incident occurred.

If Qwen3 is unavailable or returns invalid JSON, the workflow may use a labeled heuristic fallback (`planner_mode=heuristic_fallback`). The live path is Qwen3 when Ollama is reachable.

## Safety rules

- Diagnostic tools are allowlisted and read-only.
- The model cannot run SQL, shell, or infrastructure changes.
- Missing telemetry is reported as unknown. Files are never invented.
- Time windows are normalized to UTC. Naive timestamps are treated as UTC and recorded as a limitation.
- Reports cannot cite unknown `[K#]` or `EVD-*` IDs.
- IP-05 stays inconclusive when evidence is conflicting or incomplete.
- Console history is session-only. Refreshing the page clears it.

## Repository layout

| Path | Purpose |
| --- | --- |
| `backend/app/api/` | FastAPI health, investigation, scenario, and tool routes |
| `backend/app/workflows/` | The single LlamaIndex investigation workflow |
| `backend/app/investigation/` | Context, Qwen3 planner, routing, evidence ledger, RCA, report validation |
| `backend/app/rag/` | Document registry, ingestion, hybrid retrieval, citation assembly |
| `backend/app/tools/` | Allowlisted read-only diagnostic adapters |
| `backend/app/console/` | NiceGUI operations console |
| `backend/app/evaluation/` | Offline retrieval and investigation scoring |
| `backend/app/observability/` | Phoenix registration and explicit spans |
| `backend/alembic/` | PostgreSQL / pgvector schema migrations |
| `backend/tests/` | Unit and integration tests |
| `data/documents/` | Approved RAG corpus: architecture, runbooks, policies, postmortems |
| `data/scenarios/` | Synthetic telemetry for IP-01-A through IP-05 |
| `data/evaluation/` | Retrieval and investigation eval datasets |
| `docs/` | Architecture decisions, setup, evaluation reports, audits |
| `frontend/` | NiceGUI console notes. There is no Next.js app |
| `scripts/` | Environment and dependency checks |

## Diagnostic tools

All tools are read-only and scenario-scoped:

| Tool | What it reads |
| --- | --- |
| `query_payment_db_pool` | SQLAlchemy / application pool gauges |
| `query_pg_stat_activity` | PostgreSQL backend snapshot |
| `query_service_logs` | Service logs |
| `query_health_probes` | Liveness and readiness probes |
| `query_http_metrics` | HTTP outcome metrics |
| `query_payorbis_metrics` | PayOrbis client metrics |
| `query_provider_charges` | Provider charge and idempotency records |
| `query_rabbitmq_queues` | Queue depth and unacked messages |
| `query_msggrid_metrics` | MsgGrid notification metrics |
| `query_deployment_events` | Deployment and configuration events |

## Demo scenarios

| ID | Family |
| --- | --- |
| IP-01-A … IP-01-E | Payment database and pool mechanisms |
| IP-02 | PayOrbis timeout and unknown payment outcome |
| IP-03 | Notification / RabbitMQ backlog |
| IP-04 | MsgGrid credential rejection |
| IP-05 | Conflicting or incomplete evidence; must remain inconclusive |

## Quick start

Requirements: macOS, Python 3.11, uv, Docker Desktop, and host Ollama with `qwen3:4b` and `embeddinggemma`.

```bash
cd ~/Projects/IncidentPilot
cp .env.example .env
docker compose up -d
cd backend
uv python pin 3.11
uv sync --group dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd ~/Projects/IncidentPilot/backend
uv run python -m app.console
```

Useful URLs:

- API health: http://localhost:8000/health
- Readiness: http://localhost:8000/health/ready
- Console: http://127.0.0.1:8080
- Phoenix: http://localhost:6006

If the RAG index is not already present:

```bash
cd backend
uv run python -m app.rag.cli ingest
uv run python -m app.rag.cli validate-index
```

Do not run `ollama pull` unless you intend to download models. Existing local models should be preserved.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness |
| GET | `/health/dependencies` | Postgres, Ollama, Phoenix |
| GET | `/health/ready` | Investigation readiness, including models and the active RAG index |
| GET | `/v1/scenarios` | Approved scenario IDs |
| GET | `/v1/tools` | Allowlisted diagnostic tools |
| POST | `/v1/investigations` | Run one investigation |

Example:

```bash
curl -sS http://127.0.0.1:8000/v1/investigations \
  -H 'Content-Type: application/json' \
  -d '{
    "incident_id": "IP-01-A",
    "description": "Checkout latency and 503s on payment-service. The SQLAlchemy QueuePool is fully checked out.",
    "affected_service": "payment-service",
    "environment": "production",
    "severity": "sev-1",
    "time_window_start": "2026-11-04T14:02:00Z",
    "time_window_end": "2026-11-04T14:47:00Z"
  }'
```

## Tests and evaluation

```bash
cd backend
uv run ruff check app tests
uv run pytest tests/unit -q
```

Retrieval evaluation:

```bash
uv run python -m app.rag.cli evaluate
```

Investigation evaluation. Default pytest uses the heuristic planner and does not call Ollama. Live scoring is explicit:

```bash
uv run python -m app.rag.cli evaluate-investigation
uv run python -m app.rag.cli evaluate-investigation --live
```

RAGAS is optional and is reported as skipped when it is not run. Evaluation has no pass/fail quality gate.

## Stack

Python 3.11 · uv · FastAPI · Pydantic · SQLAlchemy 2.x · Alembic · LlamaIndex Workflows · PostgreSQL 16 + pgvector · Ollama · NiceGUI · Phoenix · OpenTelemetry · Pytest · Ruff · Docker Compose

Ollama stays on the Mac host. Compose runs PostgreSQL and Phoenix only.

## Documentation

- Setup: `docs/setup/environment.md`
- Architecture: `docs/architecture/overview.md`
- Decisions: `docs/architecture/decisions.md`
- Demo scenarios: `docs/demo-scenarios/README.md`
- Evaluation plan: `docs/evaluation/plan.md`
- Full-system audit: `docs/audits/incidentpilot-full-system-audit.md`
- Remediation report: `docs/audits/incidentpilot-remediation-report.md`

## Current status

This is a portfolio / lab system. The live investigation path uses Qwen3, retrieved knowledge, and read-only tools. It is suitable for local demonstration with known limitations, including incomplete hypothesis updates on some cases and an IP-03 outcome that can remain inconclusive. It is not production-ready.

Configured chat and embedding models may need an approved `ollama pull` if they are not already on the machine.
