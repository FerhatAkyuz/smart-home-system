"""Varlık uç noktaları ve varlık koşullu kurallar (uçtan uca)."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}
MEMBER = {"Authorization": "Bearer member-token"}
GUEST = {"Authorization": "Bearer guest-token"}


@pytest.fixture
def client():
    container = build_container(
        SettingsData(simulation=False, exit_delay_seconds=0, entry_delay_seconds=0),
        clock=lambda: datetime(2026, 12, 16, 14, 0),
    )
    with TestClient(create_app(container)) as c:
        c.container = container
        yield c


def _ids(client):
    users = client.get("/api/users", headers=ADMIN).json()
    return {u["role"]: u["id"] for u in users}


def test_residents_are_seeded_users_except_guest(client):
    body = client.get("/api/presence", headers=GUEST).json()
    assert body["occupied"] is True
    assert {r["name"] for r in body["residents"]} == {"Ferhat", "Aile Üyesi"}
    assert client.get("/api/dashboard", headers=ADMIN).json()["presence"]["home_count"] == 2


def test_everyone_leaving_arms_alarm_and_arrival_disarms(client):
    ids = _ids(client)
    client.post("/api/presence/me", json={"home": False, "source": "geofence"}, headers=MEMBER)
    assert client.get("/api/security", headers=ADMIN).json()["mode"] == "disarmed"
    r = client.post("/api/presence/me", json={"home": False, "source": "geofence"}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["occupied"] is False
    assert client.get("/api/security", headers=ADMIN).json()["mode"] == "armed_away"

    topics = [e["topic"] for e in client.get("/api/events?limit=50", headers=ADMIN).json()]
    assert "presence.occupancy_changed" in topics and "security.mode_changed" in topics

    client.post(f"/api/presence/{ids['member']}", json={"home": True}, headers=ADMIN)
    assert client.get("/api/security", headers=ADMIN).json()["mode"] == "disarmed"


def test_member_cannot_change_someone_else(client):
    ids = _ids(client)
    r = client.post(f"/api/presence/{ids['admin']}", json={"home": False}, headers=MEMBER)
    assert r.status_code == 403


def test_guest_is_not_a_resident(client):
    r = client.post("/api/presence/me", json={"home": False}, headers=GUEST)
    assert r.status_code == 404 and r.json()["error"]["code"] == "RESIDENT_NOT_FOUND"


def test_invalid_source_is_rejected(client):
    r = client.post("/api/presence/me", json={"home": False, "source": "telepati"}, headers=ADMIN)
    assert r.status_code == 422


def test_presence_condition_in_rules(client):
    rule = {
        "name": "Boş evde priz kapat",
        "trigger": {"event": "presence.occupancy_changed"},
        "condition": {"presence": "away"},
        "actions": [{"type": "set", "device_id": "plug-tv", "attribute": "power", "value": False}],
    }
    created = client.post("/api/rules", json=rule, headers=ADMIN)
    assert created.status_code == 201, created.text
    assert created.json()["condition"] == {"presence": "away"}
    client.post("/api/devices/plug-tv/control", json={"attribute": "power", "value": True}, headers=ADMIN)
    for headers in (MEMBER, ADMIN):
        client.post("/api/presence/me", json={"home": False}, headers=headers)
    assert client.get("/api/devices/plug-tv", headers=ADMIN).json()["state"]["power"] is False

    bad = {**rule, "condition": {"presence": "belki"}}
    assert client.post("/api/rules", json=bad, headers=ADMIN).status_code == 422
