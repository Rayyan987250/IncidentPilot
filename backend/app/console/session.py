"""Investigations kept for the current console client only."""

from __future__ import annotations

from typing import Any


class SessionRuns:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, result: dict[str, Any]) -> None:
        self.items.insert(0, result)

    def get(self, index: int) -> dict[str, Any] | None:
        if 0 <= index < len(self.items):
            return self.items[index]
        return None

    def __len__(self) -> int:
        return len(self.items)
