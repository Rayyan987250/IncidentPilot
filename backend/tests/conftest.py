from app.main import create_app
from fastapi.testclient import TestClient
from pytest import fixture


@fixture
def client() -> TestClient:
    return TestClient(create_app())
