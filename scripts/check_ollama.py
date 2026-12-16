#!/usr/bin/env python3
"""Verify Ollama reachability and optional model capabilities. Does not pull models."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen3:4b")
EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "embeddinggemma")


def request(path: str, payload: dict | None = None, timeout: int = 60) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"} if data else {},
        method="GET" if data is None else "POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode())


def list_models() -> list[str]:
    tags = request("/api/tags")
    return [item["name"] for item in tags.get("models", [])]


def generate(model: str, prompt: str) -> str:
    body = request("/api/generate", {"model": model, "prompt": prompt, "stream": False})
    return str(body.get("response", "")).strip()


def embed(model: str, text: str) -> list[float]:
    body = request("/api/embed", {"model": model, "input": text})
    embeddings = body.get("embeddings") or [body.get("embedding", [])]
    return embeddings[0] if embeddings else []


def tool_call_test(model: str) -> dict:
    """Minimal tool-selection probe using Ollama chat + tools API."""
    payload = {
        "model": model,
        "stream": False,
        "messages": [
            {
                "role": "user",
                "content": "The payment service is returning 503. Use a tool if you need logs.",
            }
        ],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "query_logs",
                    "description": "Read-only search of simulated service logs",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "service": {"type": "string"},
                            "level": {"type": "string"},
                        },
                        "required": ["service"],
                    },
                },
            }
        ],
    }
    body = request("/api/chat", payload, timeout=120)
    message = body.get("message", {})
    return {
        "content": message.get("content"),
        "tool_calls": message.get("tool_calls"),
    }


def insufficient_evidence_test(model: str) -> str:
    prompt = (
        "You are an SRE investigator. You have no logs, metrics, or deployments. "
        "Did the payment database cause this outage? Answer only with "
        "INSUFFICIENT_EVIDENCE or a cause name."
    )
    return generate(model, prompt)


def main() -> int:
    print(f"ollama_base={BASE}")
    try:
        models = list_models()
    except urllib.error.URLError as exc:
        print(f"FAIL: Ollama unreachable ({exc})")
        return 1

    print(f"installed_models={models}")
    print(f"chat_model_configured={CHAT_MODEL} present={any(CHAT_MODEL in m for m in models)}")
    print(f"embed_model_configured={EMBED_MODEL} present={any(EMBED_MODEL in m for m in models)}")
    print(f"preserved_gemma3={'gemma3:4b' in models or any(m.startswith('gemma3:4b') for m in models)}")

    chat_available = any(CHAT_MODEL in m for m in models)
    embed_available = any(EMBED_MODEL in m for m in models)

    if not chat_available:
        print(
            "SKIP chat acceptance tests: configured chat model is not installed. "
            "Do not download without explicit permission."
        )
    else:
        text = generate(CHAT_MODEL, "Reply with the single word: pong")
        print(f"text_generation={text[:200]!r}")
        structured = generate(
            CHAT_MODEL,
            'Return JSON only: {"status":"ok","confidence":0.1}',
        )
        print(f"structured_output={structured[:300]!r}")
        tools = tool_call_test(CHAT_MODEL)
        print(f"tool_calling={tools}")
        stop = insufficient_evidence_test(CHAT_MODEL)
        print(f"insufficient_evidence={stop[:300]!r}")

    if not embed_available:
        print(
            "SKIP embedding tests: configured embedding model is not installed. "
            "Do not download without explicit permission."
        )
    else:
        vector = embed(EMBED_MODEL, "payment connection pool exhausted")
        print(f"embedding_dim={len(vector)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
