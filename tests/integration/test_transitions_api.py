"""Yumuşak geçiş uç noktaları ve 'fade' kural eylemi."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}
GUEST = {"Authorization": "Bearer guest-token"}


@pytest.fixture
def client():
    now = {"t": datetime(2026, 12, 16, 6, 44)}  # çarşamba
    container = build_container(SettingsData(simulation=False), clock=lambda: now["t"])
    with TestClient(create_app(container)) as c:
        c.container, c.now = container, now
        yield c


def test_fade_endpoint_and_progress(client):
    r = client.post("/api/devices/light-salon/fade", json={"to": 10, "duration_seconds": 100}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["curve"] == "perceptual"
    client.now["t"] += timedelta(seconds=50)
    progress = client.get("/api/transitions", headers=GUEST).json()
    assert progress[0]["progress"] == 0.5
    assert client.delete("/api/devices/light-salon/fade", headers=ADMIN).status_code == 204
    assert client.get("/api/transitions", headers=GUEST).json() == []


def test_guest_can_fade_lights_like_normal_control(client):
    r = client.post("/api/devices/light-salon/fade", json={"to": 10, "duration_seconds": 10}, headers=GUEST)
    assert r.status_code == 200  # misafir de ışık kontrol edebilir (CONTROL_DEVICES)
    r = client.post("/api/devices/light-salon/fade", json={"to": 10, "duration_seconds": -5}, headers=GUEST)
    assert r.status_code == 422


def test_seeded_wake_up_rule_fades_bedroom_light(client):
    c = client.container
    client.now["t"] = datetime(2026, 12, 16, 6, 45)
    c.tick()  # zamanlayıcı ClockTicked yayınlar → kural fade başlatır
    lamp = c.devices.get("light-yatak")
    assert lamp.get("power") is True and lamp.get("brightness") == 1
    client.now["t"] += timedelta(minutes=15)
    c.tick()
    assert lamp.get("brightness") == 100


def test_fade_rule_validation(client):
    rule = {
        "name": "kilit fade",
        "trigger": {"time": "07:00"},
        "actions": [{"type": "fade", "device_id": "lock-front", "to": 1, "duration_seconds": 5}],
    }
    assert client.post("/api/rules", json=rule, headers=ADMIN).status_code in (400, 422)
    rule["actions"][0] = {"type": "fade", "device_id": "light-salon", "to": 50, "duration_seconds": -1}
    assert client.post("/api/rules", json=rule, headers=ADMIN).status_code in (400, 422)
