"""HTTP client for the Incident Console. Talks to FastAPI only."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings, get_settings


def api_base(settings: Settings | None = None) -> str:
    cfg = settings or get_settings()
    return cfg.api_public_url.rstrip("/")


def build_incident_payload(
    *,
    incident_id: str,
    description: str,
    affected_service: str | None,
    environment: str | None,
    severity: str | None,
    time_window_start: str | None = None,
    time_window_end: str | None = None,
    additional_context: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "incident_id": incident_id,
        "description": description.strip(),
    }
    if affected_service:
        payload["affected_service"] = affected_service
    if environment:
        payload["environment"] = environment
    if severity:
        payload["severity"] = severity
    if time_window_start:
        payload["time_window_start"] = _as_utc_iso(time_window_start)
    if time_window_end:
        payload["time_window_end"] = _as_utc_iso(time_window_end)
    if additional_context and additional_context.strip():
        payload["additional_context"] = additional_context.strip()
    return payload


def _as_utc_iso(value: str) -> str:
    text = value.strip()
    if text.endswith("Z") or "+" in text[10:] or text.count("-") > 2:
        return text
    if "T" in text and len(text) == 16:
        return f"{text}:00Z"
    if "T" in text and len(text) == 19:
        return f"{text}Z"
    return text


async def fetch_json(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    response = await client.get(url)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("expected a JSON object")
    return body


async def fetch_scenarios(client: httpx.AsyncClient, base: str) -> list[str]:
    response = await client.get(f"{base}/v1/scenarios")
    response.raise_for_status()
    return list(response.json().get("scenarios") or [])


async def create_investigation(
    client: httpx.AsyncClient,
    base: str,
    payload: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    response = await client.post(f"{base}/v1/investigations", json=payload)
    body = response.json()
    if not isinstance(body, dict):
        return response.status_code, {"error": "unexpected response"}
    return response.status_code, body
