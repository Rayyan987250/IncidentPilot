"""Phoenix / OpenTelemetry foundation. Full span coverage is a later phase."""

from app.core.config import Settings


def configure_phoenix(settings: Settings) -> None:
    if not settings.phoenix_enabled:
        return

    try:
        from phoenix.otel import register
    except Exception:
        # Phoenix UI still runs in Docker; SDK wiring is best-effort in bootstrap.
        return

    register(
        project_name=settings.phoenix_project_name,
        endpoint=settings.phoenix_endpoint,
        batch=True,
        auto_instrument=False,
    )
