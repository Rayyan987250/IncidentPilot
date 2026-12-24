from unittest.mock import AsyncMock

from app.investigation.context import build_investigation_context
from app.schemas.investigation import IncidentRequest, InvestigationResult
from fastapi.testclient import TestClient


def test_list_scenarios(client: TestClient) -> None:
    response = client.get("/v1/scenarios")
    assert response.status_code == 200
    body = response.json()
    assert "IP-01-A" in body["scenarios"]
    assert "IP-05" in body["scenarios"]


def test_list_tools_are_read_only(client: TestClient) -> None:
    response = client.get("/v1/tools")
    assert response.status_code == 200
    tools = response.json()["tools"]
    assert {row["name"] for row in tools} >= {"query_payment_db_pool", "query_rabbitmq_queues"}
    assert all(row["read_only"] is True for row in tools)


def test_create_investigation_unknown_scenario(client: TestClient) -> None:
    response = client.post(
        "/v1/investigations",
        json={"incident_id": "IP-99", "description": "nope"},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "unknown_scenario"
    assert body["type"] == "investigation_error"


def test_create_investigation_runs_workflow(client: TestClient, monkeypatch) -> None:
    request = IncidentRequest(
        incident_id="IP-01-A",
        description="checkout timeouts and SQLAlchemy pool errors",
        affected_service="payment-service",
        environment="production",
        severity="sev-1",
    )
    fake = InvestigationResult(
        request=request,
        context=build_investigation_context(request),
        knowledge_status="unused",
        outcome="inconclusive",
        diagnostic_rounds=1,
    )
    monkeypatch.setattr(
        "app.api.investigations.start_investigation",
        AsyncMock(return_value=fake),
    )
    response = client.post(
        "/v1/investigations",
        json=request.model_dump(mode="json"),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "inconclusive"
    assert body["request"]["incident_id"] == "IP-01-A"
