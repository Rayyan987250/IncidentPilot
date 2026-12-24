"""Redact secrets and bound previews. Never log full retrieved documents."""

from __future__ import annotations

import hashlib
import re

_SECRET_LINE = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|token|authorization|bearer)"
    r"\s*[:=]\s*\S+"
)
_BEARER = re.compile(r"(?i)\bbearer\s+\S+")
_URL_CREDS = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@")
_KEYISH = re.compile(r"(?i)\b(sk|rk|pk)-[A-Za-z0-9_-]{8,}")
_ENV_FILE = re.compile(r"(?i)(?:^|[^\w.])\.env(?:\b|/)")

PREVIEW_CHARS = 80


def fingerprint_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def redact(value: str) -> str:
    text = _SECRET_LINE.sub(lambda m: m.group(1) + "=[REDACTED]", value)
    text = _BEARER.sub("Bearer [REDACTED]", text)
    text = _URL_CREDS.sub(r"\1[REDACTED]:[REDACTED]@", text)
    text = _KEYISH.sub("[REDACTED]", text)
    if _ENV_FILE.search(text):
        text = _ENV_FILE.sub(" [redacted-env-path] ", text)
    return text


def preview(value: str, *, limit: int = PREVIEW_CHARS) -> str:
    cleaned = redact(value).replace("\n", " ")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1] + "…"
