from app.console.client import build_incident_payload


def test_build_incident_payload_omits_empty_optionals() -> None:
    payload = build_incident_payload(
        incident_id="IP-05",
        description=" conflicting checkout signals ",
        affected_service=None,
        environment="",
        severity=None,
    )
    assert payload == {
        "incident_id": "IP-05",
        "description": "conflicting checkout signals",
    }


def test_build_incident_payload_includes_allowlisted_fields() -> None:
    payload = build_incident_payload(
        incident_id="IP-01-A",
        description="pool timeouts",
        affected_service="payment-service",
        environment="production",
        severity="sev-1",
    )
    assert payload["affected_service"] == "payment-service"
    assert payload["environment"] == "production"
    assert payload["severity"] == "sev-1"


def test_build_incident_payload_includes_window_and_context() -> None:
    payload = build_incident_payload(
        incident_id="IP-01-A",
        description="pool timeouts",
        affected_service="payment-service",
        environment="production",
        severity="sev-1",
        time_window_start="2026-11-04T14:02:00",
        time_window_end="2026-11-04T14:47:00",
        additional_context="  replica pay-1  ",
    )
    assert payload["time_window_start"] == "2026-11-04T14:02:00Z"
    assert payload["additional_context"] == "replica pay-1"
