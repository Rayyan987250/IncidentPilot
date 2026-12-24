"""Bounded Qwen3 chat via LlamaIndex Ollama. The model cannot execute tools."""

from __future__ import annotations

import json
from typing import Any

from llama_index.core.llms import ChatMessage, MessageRole
from llama_index.llms.ollama import Ollama

from app.core.config import Settings, get_settings
from app.investigation.errors import InvestigationError


class ChatUnavailable(InvestigationError):
    def __init__(self, message: str, *, code: str = "chat_unavailable") -> None:
        super().__init__(message, code=code, status_code=503)


def build_chat_llm(settings: Settings | None = None) -> Ollama:
    cfg = settings or get_settings()
    return Ollama(
        model=cfg.ollama_chat_model,
        base_url=cfg.ollama_url_for_runtime(),
        request_timeout=90.0,
        temperature=0.0,
        json_mode=True,
        thinking=False,
        additional_kwargs={"num_predict": 2048, "format": "json"},
    )


def complete_json(
    *,
    system: str,
    user: str,
    settings: Settings | None = None,
    llm: Ollama | None = None,
) -> dict[str, Any]:
    client = llm or build_chat_llm(settings)
    try:
        response = client.chat(
            [
                ChatMessage(role=MessageRole.SYSTEM, content=system),
                ChatMessage(role=MessageRole.USER, content=user),
            ]
        )
    except Exception as exc:
        raise ChatUnavailable(
            f"chat model failed: {type(exc).__name__}",
            code="chat_unavailable",
        ) from exc
    text = str(response.message.content or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    if "</think>" in text:
        text = text.split("</think>", 1)[1].strip()
    if not text:
        raise ChatUnavailable("chat model returned empty content", code="chat_invalid_output")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                payload = json.loads(text[start : end + 1])
            except json.JSONDecodeError as inner:
                raise ChatUnavailable(
                    "chat model returned invalid JSON",
                    code="chat_invalid_output",
                ) from inner
        else:
            raise ChatUnavailable(
                "chat model returned invalid JSON",
                code="chat_invalid_output",
            ) from exc
    if not isinstance(payload, dict):
        raise ChatUnavailable("chat model JSON must be an object", code="chat_invalid_output")
    return payload
