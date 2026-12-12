from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi.testclient import TestClient

from api import app
from sandbox import connect, initialize


def test_alert_redelivery(monkeypatch):
    initialize()
    monkeypatch.setenv("ALERT_TOKEN", "test-alert")
    temporal = AsyncMock()
    monkeypatch.setattr(app.state, "client", temporal, raising=False)
    client = TestClient(app)
    body = {
        "alerts": [{"fingerprint": str(uuid4()), "startsAt": "2026-12-12T00:00:00Z"}]
    }
    assert client.post("/api/alerts", json=body).status_code == 401
    headers = {"Authorization": "Bearer test-alert"}
    key = client.post("/api/alerts", headers=headers, json=body).json()[0]
    try:
        assert client.post("/api/alerts", headers=headers, json=body).json() == [key]
        temporal.start_workflow.assert_awaited_once()
        assert (
            client.post(
                f"/api/incidents/{key}/decision", json={"action": "x", "approve": True}
            ).status_code
            == 403
        )
    finally:
        with connect() as db:
            db.execute("DELETE FROM sample WHERE incident=%s", (key,))
            db.execute("DELETE FROM incident WHERE id=%s", (key,))
