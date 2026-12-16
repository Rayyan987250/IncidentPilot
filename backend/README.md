# IncidentPilot backend

```bash
uv sync --group dev
uv run uvicorn app.main:app --reload --port 8000
uv run pytest tests/unit -q
uv run ruff check app tests
uv run alembic upgrade head
```

Interpreter: `backend/.venv/bin/python` (Python 3.11).
