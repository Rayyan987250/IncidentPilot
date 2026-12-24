"""Display labels for investigation payloads. No invented status."""

from __future__ import annotations


def outcome_tone(outcome: str) -> str:
    return {
        "confirmed": "ok",
        "likely": "info",
        "inconclusive": "warn",
        "insufficient_data": "crit",
    }.get(outcome, "info")


def knowledge_tone(status: str) -> str:
    return {
        "ready": "ok",
        "partial": "warn",
        "insufficient_context": "warn",
        "retrieval_failed": "crit",
        "unused": "info",
    }.get(status, "info")


def tool_tone(status: str) -> str:
    return {"ok": "ok", "unknown": "warn", "error": "crit", "rejected": "crit"}.get(status, "info")


def kind_label(kind: str) -> str:
    return {"direct": "Fact", "derived": "Derived"}.get(kind, kind)


def run_label(index: int, payload: dict) -> str:
    request = payload.get("request") or {}
    incident = request.get("incident_id") or "run"
    outcome = payload.get("outcome") or "unknown"
    return f"{index + 1}. {incident} · {outcome}"
