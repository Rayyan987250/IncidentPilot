# Development environment

## Requirements

- macOS, Apple Silicon
- Python 3.11 (Homebrew or uv-managed). Do not use `/usr/bin/python3`.
- [uv](https://docs.astral.sh/uv/)
- Docker Desktop
- Ollama on the host
- Git
- NiceGUI console (same Python 3.11 / uv as the backend)

## First-time setup

```bash
cd ~/Projects/IncidentPilot
cp .env.example .env   # already created locally; keep secrets out of git
docker compose up -d
cd backend
uv python pin 3.11
uv sync --group dev
cd ..
uv run --project backend python scripts/verify_setup.py
```

Start the API from `backend/`:

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Health: `http://localhost:8000/health`  
Dependencies: `http://localhost:8000/health/dependencies`  
Readiness: `http://localhost:8000/health/ready`  
Phoenix: `http://localhost:6006`  
PostgreSQL: `localhost:5432`  
Ollama: `http://localhost:11434`

## Daily workflow

1. `docker compose up -d` (Postgres + Phoenix)
2. Confirm Ollama is running (`curl http://localhost:11434/api/tags`)
3. `cd backend && uv run uvicorn app.main:app --reload --port 8000`
4. Run `uv run pytest tests/unit -q` before committing
5. `docker compose stop` when done (do not `down -v`; volumes must be kept)

## Ollama models

Configured (not auto-downloaded):

- Chat: `qwen3:4b`
- Embeddings: `embeddinggemma`

Existing local models must be preserved, including `gemma3:4b`.

Do not `ollama pull` unless the project owner approves the download.

## Host vs Docker hostnames

The API runs on macOS by default and uses `localhost`.

If the API later runs in Compose, set `APP_IN_DOCKER=true` so Ollama is reached at `host.docker.internal`.

## Frontend (NiceGUI)

See `frontend/README.md`. From `backend/`:

```bash
uv run python -m app.console
```

Console: `http://127.0.0.1:8080` (calls `http://127.0.0.1:8000`). Node.js is not required.
