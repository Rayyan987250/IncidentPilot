"""Deterministic token counting for chunk budgets.

Phase 2 uses a local regex tokenizer (word characters or single punctuation).
It is a budget counter only — not EmbeddingGemma's tokenizer and not tiktoken.
tiktoken would download ``cl100k_base`` at runtime; that is not acceptable for
offline tests or CI.
"""

from __future__ import annotations

import re

TOKEN_PATTERN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
TOKENIZER_NAME = "incidentpilot_regex_v1"

TARGET_CHUNK_TOKENS = 500
MAX_CHUNK_TOKENS = 700
MIN_CHUNK_TOKENS = 100
OVERLAP_TOKENS = 75
# Leave room for heading prefix + overlap inside the 700-token cap.
MAX_BODY_TOKENS = 520


def token_spans(text: str) -> list[re.Match[str]]:
    return list(TOKEN_PATTERN.finditer(text))


def token_ids(text: str) -> list[str]:
    return [m.group(0) for m in token_spans(text)]


def count_tokens(text: str) -> int:
    if not text:
        return 0
    return len(token_ids(text))


def last_n_token_text(text: str, n: int) -> str:
    spans = token_spans(text)
    if n <= 0 or not spans:
        return ""
    start = spans[-n].start() if len(spans) >= n else spans[0].start()
    return text[start:]
