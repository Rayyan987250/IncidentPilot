from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import engine

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "incidentpilot"}


@router.get("/health/dependencies")
async def health_dependencies() -> dict[str, object]:
    settings = get_settings()
    checks: dict[str, object] = {"app": "ok"}

    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception as exc:  # noqa: BLE001 — health check must not crash
        checks["postgres"] = f"error: {type(exc).__name__}"

    try:
        import httpx

        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{settings.ollama_url_for_runtime()}/api/tags")
            response.raise_for_status()
        checks["ollama"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["ollama"] = f"error: {type(exc).__name__}"

    try:
        import httpx

        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{settings.phoenix_endpoint}/healthz")
            response.raise_for_status()
        checks["phoenix"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["phoenix"] = f"error: {type(exc).__name__}"

    degraded = any(value != "ok" and key != "app" for key, value in checks.items())
    overall = "degraded" if degraded else "ok"
    return {"status": overall, "checks": checks}
