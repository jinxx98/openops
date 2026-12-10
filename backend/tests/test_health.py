from fastapi.testclient import TestClient

from openops.main import create_app


def test_health_returns_ok() -> None:
    response = TestClient(create_app()).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_unknown_route_is_404() -> None:
    assert TestClient(create_app()).get("/api/v1/nope").status_code == 404
