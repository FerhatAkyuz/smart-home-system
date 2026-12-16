"""GET /api/time-travel uçtan uca."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}
GUEST = {"Authorization": "Bearer guest-token"}


@pytest.fixture(params=["memory", "sqlite"])
def client(request, tmp_path):
    db = str(tmp_path / "tt.db") if request.param == "sqlite" else ""
    container = build_container(SettingsData(simulation=False, db_path=db, exit_delay_seconds=0))
    with TestClient(create_app(container)) as c:
        yield c


def _now_iso() -> str:
    moment = datetime.now(UTC)
    while datetime.now(UTC) <= moment:
        pass
    return moment.isoformat()


def test_past_state_and_changes(client):
    client.post("/api/devices/light-salon/control", json={"attribute": "brightness", "value": 30}, headers=ADMIN)
    at = _now_iso()
    client.post("/api/devices/light-salon/control", json={"attribute": "brightness", "value": 80}, headers=ADMIN)
    client.post("/api/security/arm", json={"mode": "away", "pin": "1234"}, headers=ADMIN)

    r = client.get("/api/time-travel", params={"at": at}, headers=GUEST)
    assert r.status_code == 200
    body = r.json()
    assert body["complete"] is True
    assert body["devices"]["light-salon"]["state"]["brightness"] == 30
    assert body["security_mode"] == "disarmed"
    assert {"device_id": "light-salon", "name": "Salon Avize", "attribute": "brightness", "then": 30, "now": 80} in (
        body["changes"]
    )


def test_before_history_is_marked_incomplete(client):
    long_ago = (datetime.now(UTC) - timedelta(days=30)).isoformat()
    body = client.get("/api/time-travel", params={"at": long_ago}, headers=ADMIN).json()
    assert body["complete"] is False and body["note"]


def test_bad_inputs(client):
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert client.get("/api/time-travel", params={"at": future}, headers=ADMIN).status_code == 422
    assert client.get("/api/time-travel", params={"at": "dün"}, headers=ADMIN).status_code == 422
    assert client.get("/api/time-travel", params={"at": future}).status_code == 401
