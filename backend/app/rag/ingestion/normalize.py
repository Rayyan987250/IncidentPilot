"""Deterministic Markdown normalization. Does not rewrite meaning."""

from __future__ import annotations

import hashlib
import re

from app.rag.ingestion.registry import _FRONTMATTER_RE

_TRAILING_WS = re.compile(r"[ \t]+$", re.MULTILINE)
_MAX_BLANKS = re.compile(r"\n{3,}")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def split_frontmatter(raw: str) -> tuple[str, str, int]:
    """Return (frontmatter_yaml, body, body_start_line 1-indexed)."""
    match = _FRONTMATTER_RE.match(raw)
    if not match:
        return "", raw, 1
    fm = match.group(1)
    body = raw[match.end() :]
    # Lines consumed: opening ---, fm lines, closing ---
    consumed = raw[: match.end()].count("\n")
    body_start = consumed + 1
    if body.startswith("\n"):
        body = body[1:]
        body_start += 1
    return fm, body, body_start


def normalize_body(body: str) -> str:
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    text = _TRAILING_WS.sub("", text)
    text = _MAX_BLANKS.sub("\n\n", text)
    return text.strip("\n") + ("\n" if text.strip() else "")
