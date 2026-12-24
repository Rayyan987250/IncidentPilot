"""Build a safe PostgreSQL OR tsquery from technical investigation text."""

from __future__ import annotations

import re

_TOKEN = re.compile(r"[A-Za-z0-9_]+")
_STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "of",
        "on",
        "or",
        "the",
        "to",
        "with",
        "that",
        "this",
        "was",
        "were",
        "near",
        "after",
        "before",
    }
)


def keyword_or_query(query: str, *, limit: int = 24) -> str:
    tokens: list[str] = []
    seen: set[str] = set()
    for raw in _TOKEN.findall(query):
        token = raw.lower()
        if token in _STOP or len(token) < 2:
            continue
        if token in seen:
            continue
        seen.add(token)
        tokens.append(token)
        if len(tokens) >= limit:
            break
    return " | ".join(tokens)
