import os

import pytest
from fastapi.testclient import TestClient

from app.api import health
from app.database import session
from app.main import app

client = TestClient(app)


def test_health_reports_service_and_version() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "AgentIQ", "version": "0.10.0"}
    assert response.headers["x-request-id"]


def test_ready_returns_503_when_database_is_down(monkeypatch: pytest.MonkeyPatch) -> None:
    # A real engine pointed at a closed port, so the true failure path runs.
    broken = session.build_engine(
        "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none", connect_timeout=1
    )
    monkeypatch.setattr(session, "get_engine", lambda: broken)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "database": "down"}


@pytest.mark.database
def test_ready_returns_200_with_real_database(monkeypatch: pytest.MonkeyPatch) -> None:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    engine = session.build_engine(url)
    monkeypatch.setattr(session, "get_engine", lambda: engine)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "up"}


def test_unhandled_errors_do_not_leak_details(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode() -> bool:
        raise RuntimeError("secret connection string")

    monkeypatch.setattr(health, "database_is_reachable", explode)
    response = client.get("/ready")
    assert response.status_code == 500
    assert "secret" not in response.text


def test_cors_allows_only_the_configured_frontend() -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in blocked.headers
