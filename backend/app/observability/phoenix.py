"""Phoenix / OpenTelemetry foundation. RAG spans are explicit, not auto_instrument."""

from app.core.config import Settings
from app.observability.tracing import instrument_llama_index

_phoenix_registered = False


def otlp_http_endpoint(phoenix_endpoint: str) -> str:
    base = phoenix_endpoint.rstrip("/")
    if base.endswith("/v1/traces"):
        return base
    return f"{base}/v1/traces"


def configure_phoenix(settings: Settings) -> None:
    global _phoenix_registered
    if not settings.phoenix_enabled:
        instrument_llama_index(hide_prompts=True)
        return

    try:
        from phoenix.otel import register
    except Exception:
        instrument_llama_index(hide_prompts=True)
        return

    if not _phoenix_registered:
        register(
            project_name=settings.phoenix_project_name,
            endpoint=otlp_http_endpoint(settings.phoenix_endpoint),
            protocol="http/protobuf",
            batch=True,
            auto_instrument=False,
        )
        _phoenix_registered = True
    instrument_llama_index(hide_prompts=True)


def reset_phoenix_registration_for_tests() -> None:
    global _phoenix_registered
    _phoenix_registered = False
