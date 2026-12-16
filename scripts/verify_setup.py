#!/usr/bin/env python3
"""Run bootstrap verification checks and print a pass/fail summary."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


def run(label: str, cmd: list[str], cwd: Path | None = None) -> bool:
    print(f"\n== {label} ==")
    completed = subprocess.run(cmd, cwd=cwd)
    ok = completed.returncode == 0
    print(f"{label}: {'PASS' if ok else 'FAIL'}")
    return ok


def main() -> int:
    python = BACKEND / ".venv" / "bin" / "python"
    if not python.exists():
        print("FAIL: backend/.venv missing. Run: cd backend && uv sync --group dev")
        return 1

    results: list[bool] = []
    results.append(run("environment", [str(python), str(ROOT / "scripts" / "check_environment.py")]))
    results.append(run("ollama", [str(python), str(ROOT / "scripts" / "check_ollama.py")]))
    results.append(run("database", [str(python), str(ROOT / "scripts" / "check_database.py")]))
    results.append(
        run(
            "imports",
            [
                str(python),
                "-c",
                "from llama_index.core import VectorStoreIndex; "
                "from llama_index.llms.ollama import Ollama; "
                "from llama_index.embeddings.ollama import OllamaEmbedding; "
                "from llama_index.vector_stores.postgres import PGVectorStore; "
                "from llama_index.core.workflow import Workflow; "
                "print('llamaindex_ok')",
            ],
            cwd=BACKEND,
        )
    )
    results.append(
        run(
            "pytest",
            [str(python), "-m", "pytest", "tests/unit", "-q"],
            cwd=BACKEND,
        )
    )
    results.append(
        run(
            "ruff",
            [str(BACKEND / ".venv" / "bin" / "ruff"), "check", "app", "tests"],
            cwd=BACKEND,
        )
    )
    passed = sum(results)
    print(f"\nSummary: {passed}/{len(results)} check groups passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
