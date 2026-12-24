from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import SyncSessionLocal, engine
from app.rag.persistence.lifecycle import get_active_version

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "incidentpilot"}


async def _dependency_checks(*, include_models: bool) -> dict[str, object]:
    settings = get_settings()
    checks: dict[str, object] = {"app": "ok"}

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as exc:  # noqa: BLE001 — health check must not crash
        checks["postgres"] = f"error: {type(exc).__name__}"

    if include_models:
        try:
            session = SyncSessionLocal()
            try:
                row = session.execute(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                ).first()
                checks["pgvector"] = "ok" if row else "missing"
                active = get_active_version(session)
                checks["rag_index"] = "ok" if active is not None else "missing"
            finally:
                session.close()
        except Exception as exc:  # noqa: BLE001
            checks["pgvector"] = f"error: {type(exc).__name__}"
            checks["rag_index"] = f"error: {type(exc).__name__}"

    try:
        import httpx

        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{settings.ollama_url_for_runtime()}/api/tags")
            response.raise_for_status()
            names = {
                str(item.get("name") or "")
                for item in (response.json().get("models") or [])
                if isinstance(item, dict)
            }
        checks["ollama"] = "ok"
        if include_models:
            chat = settings.ollama_chat_model
            embed = settings.ollama_embed_model
            chat_ok = any(name == chat or name.startswith(f"{chat}:") for name in names)
            checks["chat_model"] = "ok" if chat_ok else "missing"
            checks["embed_model"] = (
                "ok"
                if any(name == embed or name.startswith(f"{embed}:") for name in names)
                else "missing"
            )
    except Exception as exc:  # noqa: BLE001
        checks["ollama"] = f"error: {type(exc).__name__}"
        if include_models:
            checks["chat_model"] = "unknown"
            checks["embed_model"] = "unknown"

    try:
        import httpx

        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{settings.phoenix_endpoint}/healthz")
            response.raise_for_status()
        checks["phoenix"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["phoenix"] = f"error: {type(exc).__name__}"

    return checks


@router.get("/health/dependencies")
async def health_dependencies() -> dict[str, object]:
    checks = await _dependency_checks(include_models=False)
    degraded = any(value != "ok" and key != "app" for key, value in checks.items())
    overall = "degraded" if degraded else "ok"
    return {"status": overall, "checks": checks}


@router.get("/health/ready")
async def health_ready() -> dict[str, object]:
    checks = await _dependency_checks(include_models=True)
    required = (
        "postgres",
        "pgvector",
        "rag_index",
        "ollama",
        "chat_model",
        "embed_model",
    )
    ready = all(checks.get(name) == "ok" for name in required)
    return {
        "status": "ready" if ready else "not_ready",
        "liveness": "ok",
        "checks": checks,
        "optional": {"phoenix": checks.get("phoenix")},
    }
