from fastapi.testclient import TestClient


def test_missing_description_uses_stable_422(client: TestClient) -> None:
    response = client.post("/v1/investigations", json={"incident_id": "IP-01-A"})
    assert response.status_code == 422
    body = response.json()
    assert body["type"] == "validation_error"
    assert body["code"] == "invalid_request"
    assert body["error"] == "Request validation failed"
    assert isinstance(body["details"], list)


def test_invalid_enum_like_service_is_application_error(client: TestClient) -> None:
    response = client.post(
        "/v1/investigations",
        json={
            "incident_id": "IP-01-A",
            "description": "timeouts",
            "affected_service": "redis",
        },
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "invalid_request"
    assert "error" in body


def test_invalid_time_window_rejected(client: TestClient) -> None:
    response = client.post(
        "/v1/investigations",
        json={
            "incident_id": "IP-01-A",
            "description": "timeouts",
            "time_window_start": "2026-11-04T16:00:00Z",
            "time_window_end": "2026-11-04T15:00:00Z",
        },
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_time_window"


def test_health_ready_reports_component_status(client: TestClient) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["liveness"] == "ok"
    assert "checks" in body
    assert "postgres" in body["checks"]
    assert body["status"] in {"ready", "not_ready"}
