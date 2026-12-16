#!/usr/bin/env python3
"""Report local toolchain versions for IncidentPilot."""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd: list[str]) -> str:
    try:
        completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
        return (completed.stdout or completed.stderr).strip().splitlines()[0]
    except OSError as exc:
        return f"unavailable ({exc})"


def main() -> int:
    print("IncidentPilot environment audit")
    print(f"os={platform.platform()}")
    print(f"arch={platform.machine()}")
    print(f"python={sys.version.split()[0]} executable={sys.executable}")
    print(f"uv={run(['uv', '--version'])}")
    print(f"git={run(['git', '--version'])}")
    print(f"docker={run(['docker', '--version'])}")
    print(f"docker compose={run(['docker', 'compose', 'version'])}")
    print(f"ollama={run(['ollama', '--version'])}")
    print(f"node={run(['node', '--version']) if shutil.which('node') else 'not found'}")
    print(f"npm={run(['npm', '--version']) if shutil.which('npm') else 'not found'}")
    venv_python = ROOT / "backend" / ".venv" / "bin" / "python"
    print(f"project_venv={venv_python if venv_python.exists() else 'missing'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
