"""Phoenix availability. Span hierarchy is asserted in unit tests with an in-memory exporter."""

from __future__ import annotations

import httpx
import pytest
from app.core.config import get_settings

pytestmark = pytest.mark.integration


def test_phoenix_health_if_running() -> None:
    settings = get_settings()
    try:
        response = httpx.get(f"{settings.phoenix_endpoint}/healthz", timeout=2.0)
        response.raise_for_status()
    except Exception:
        pytest.skip("Phoenix is not available")
    assert response.status_code < 400
