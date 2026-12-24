# Incident Console

Python **NiceGUI** UI. It calls FastAPI over HTTP. Not Next.js.

## Run

Start the API, then the console (same `backend/.venv`):

```bash
cd backend
uv run uvicorn app.main:app --reload --port 8000
uv run python -m app.console
```

- API: http://127.0.0.1:8000
- Console: http://127.0.0.1:8080
- Health: http://127.0.0.1:8000/health

## Screens

Application shell with sidebar navigation:

1. Overview — API health and dependency checks
2. New Investigation — intake and result
3. Investigations — runs from this browser session only
4. Evidence Explorer — `EVD-TOOL-*` rows from the selected session run
5. Knowledge Base — resolved `[K#]` citations, titles, types, paths, and excerpts
6. Evaluation — no scores (the API does not serve them)
7. Observability — dependency reachability and the Phoenix URL
8. Settings — read-only console configuration

Light and dark themes are available from the top bar.

The console never reads ground truth and never offers production remediation.
