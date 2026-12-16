#!/usr/bin/env python3
"""Verify PostgreSQL connectivity and pgvector without printing credentials."""

from __future__ import annotations

import os
import sys
from urllib.parse import urlparse

from sqlalchemy import create_engine, text


def main() -> int:
    url = os.environ.get(
        "DATABASE_URL_SYNC",
        "postgresql+psycopg://incidentpilot:change_me@localhost:5432/incidentpilot",
    )
    parsed = urlparse(url.replace("postgresql+psycopg", "postgresql", 1))
    print(f"host={parsed.hostname} port={parsed.port} db={parsed.path.lstrip('/')}")

    engine = create_engine(url)
    with engine.connect() as conn:
        one = conn.execute(text("SELECT 1")).scalar()
        print(f"select_1={one}")
        ext = conn.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
        print(f"pgvector={ext or 'MISSING'}")
        version = conn.execute(text("SHOW server_version")).scalar()
        print(f"postgres_version={version}")
    return 0 if one == 1 and ext else 1


if __name__ == "__main__":
    raise SystemExit(main())
