"""Incident Console shim.

Run from backend so the project venv and `app` package resolve:

    cd backend && uv run python -m app.console
"""

from app.console.ui import run_console

if __name__ == "__main__":
    run_console()
