from fastapi.testclient import TestClient

from gesture_engine.server import app


def test_health_responde_ok() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"