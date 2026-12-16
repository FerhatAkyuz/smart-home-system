"""REST API ve WebSocket uçtan uca testleri."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}
MEMBER = {"X-API-Token": "member-token"}
GUEST = {"Authorization": "Bearer guest-token"}


@pytest.fixture
def client():
    container = build_container(
        # İstanbul saati sabit (23:00 = karanlık); makinenin saat diliminden bağımsız
        SettingsData(simulation=False, exit_delay_seconds=0, entry_delay_seconds=0, utc_offset_hours=3),
        clock=lambda: datetime(2026, 12, 13, 23, 0),
    )
    with TestClient(create_app(container)) as c:
        c.container = container
        yield c


def test_health_and_index(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["persistence"] == "memory"
    assert "Akıllı Ev" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/docs").status_code == 200


def test_authentication_required(client):
    assert client.get("/api/devices").status_code == 401
    body = client.get("/api/devices", headers={"Authorization": "Bearer nope"}).json()
    assert body["error"]["code"] == "AUTHENTICATION_FAILED"
    assert client.get("/api/me?token=guest-token").json()["role"] == "guest"


def test_device_endpoints(client):
    devices = client.get("/api/devices", headers=GUEST).json()
    assert len(devices) == 24
    assert len(client.get("/api/devices?room_id=salon&type=light", headers=GUEST).json()) == 2
    assert client.get("/api/devices/light-salon", headers=GUEST).json()["vendor"] == "lumi"
    assert client.get("/api/devices/nope", headers=GUEST).status_code == 404
    assert len(client.get("/api/devices/catalog", headers=GUEST).json()) == 12
    health = client.get("/api/devices/health", headers=GUEST).json()
    assert sum(health["summary"].values()) == 24 and health["sensor_timeout_seconds"] == 180

    r = client.post("/api/devices/light-banyo/control", json={"attribute": "brightness", "value": 40}, headers=GUEST)
    assert r.status_code == 200 and r.json()["state"]["power"] is True
    bad = client.post("/api/devices/light-banyo/control", json={"attribute": "brightness", "value": 400}, headers=GUEST)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "INVALID_VALUE"
    ro = client.post("/api/devices/temp-salon/control", json={"attribute": "temperature", "value": 1}, headers=ADMIN)
    assert ro.status_code == 422 and ro.json()["error"]["code"] == "READ_ONLY_ATTRIBUTE"
    lock = client.post("/api/devices/lock-front/control", json={"attribute": "locked", "value": False}, headers=GUEST)
    assert lock.status_code == 403


def test_device_management(client):
    assert (
        client.post("/api/devices", json={"type": "light", "name": "X", "room_id": "salon"}, headers=MEMBER).status_code
        == 403
    )
    r = client.post(
        "/api/devices",
        json={"type": "thermostat", "name": "Ofis", "room_id": "salon", "vendor": "thermoco"},
        headers=ADMIN,
    )
    assert r.status_code == 201
    dev_id = r.json()["id"]
    assert client.patch(f"/api/devices/{dev_id}", json={"name": "Çalışma"}, headers=ADMIN).json()["name"] == "Çalışma"
    off = client.post(f"/api/devices/{dev_id}/online", json={"online": False}, headers=ADMIN).json()
    assert off["online"] is False
    blocked = client.post(f"/api/devices/{dev_id}/control", json={"attribute": "mode", "value": "eco"}, headers=ADMIN)
    assert blocked.status_code == 409
    assert client.delete(f"/api/devices/{dev_id}", headers=ADMIN).status_code == 204
    assert client.post("/api/devices", json={"type": "robot", "name": "R"}, headers=ADMIN).status_code == 422
    assert (
        client.post("/api/devices", json={"type": "light", "name": "R", "room_id": "yok"}, headers=ADMIN).status_code
        == 404
    )


def test_rooms_and_tree(client):
    r = client.post("/api/rooms", json={"name": "Çalışma Odası", "floor": "1. Kat", "icon": "💻"}, headers=ADMIN)
    assert r.status_code == 201 and r.json()["id"] == "calisma-odasi"
    assert any(x["id"] == "calisma-odasi" for x in client.get("/api/rooms", headers=GUEST).json())
    tree = client.get("/api/home/tree", headers=GUEST).json()
    assert [c["name"] for c in tree["children"]] == ["Zemin Kat", "1. Kat", "Dış Alan"]
    assert client.delete("/api/rooms/calisma-odasi", headers=ADMIN).status_code == 204
    assert client.delete("/api/rooms/calisma-odasi", headers=ADMIN).status_code == 404


def test_undo_redo_and_history(client):
    client.post("/api/devices/light-cocuk/control", json={"attribute": "power", "value": True}, headers=MEMBER)
    assert client.post("/api/history/undo", headers=MEMBER).status_code == 200
    assert client.get("/api/devices/light-cocuk", headers=MEMBER).json()["state"]["power"] is False
    assert client.post("/api/history/redo", headers=MEMBER).status_code == 200
    assert client.post("/api/history/redo", headers=MEMBER).status_code == 409
    assert client.post("/api/history/undo", headers=GUEST).status_code == 409  # başkasının işlemi
    client.post("/api/devices/light-cocuk/control", json={"attribute": "brightness", "value": 30}, headers=MEMBER)
    client.post("/api/devices/light-cocuk/control", json={"attribute": "brightness", "value": 60}, headers=ADMIN)
    conflict = client.post("/api/history/undo", headers=MEMBER)
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "UNDO_CONFLICT"
    h = client.get("/api/history", headers=MEMBER).json()
    assert {i["actor"] for i in h["items"]} >= {"Aile Üyesi", "Ferhat"}
    assert h["can_undo"] is True  # üyenin kendi yığını hâlâ dolu (çakışma yığını bozmadı)
    assert client.get("/api/events?limit=5&topic=device", headers=MEMBER).json()


def test_scenes_endpoints(client):
    scenes = client.get("/api/scenes", headers=GUEST).json()
    assert {s["id"] for s in scenes} >= {"good-night", "movie-night", "panic"}
    r = client.post("/api/scenes/movie-night/activate", headers=GUEST)
    assert r.status_code == 200 and r.json()["failures"] == []
    assert client.get("/api/devices/light-salon", headers=GUEST).json()["state"]["brightness"] == 15
    created = client.post(
        "/api/scenes",
        json={
            "name": "Parti",
            "icon": "🎉",
            "actions": [{"device_id": "light-salon", "attribute": "color", "value": "#FF00FF"}],
        },
        headers=MEMBER,
    )
    assert created.status_code == 201
    sid = created.json()["id"]
    dup = client.post(f"/api/scenes/{sid}/duplicate", json={"name": "Parti 2"}, headers=MEMBER)
    assert dup.status_code == 201
    cap = client.post("/api/scenes/capture", json={"name": "Şimdi", "device_ids": ["light-salon"]}, headers=MEMBER)
    assert cap.status_code == 201
    assert client.delete(f"/api/scenes/{sid}", headers=MEMBER).status_code == 204
    assert client.post("/api/scenes/yok/activate", headers=MEMBER).status_code == 404
    bad = client.post(
        "/api/scenes",
        json={"name": "X", "actions": [{"device_id": "light-salon", "attribute": "brightness", "value": 999}]},
        headers=MEMBER,
    )
    assert bad.status_code == 422
    assert client.post("/api/scenes", json={"name": "X", "actions": []}, headers=MEMBER).status_code == 422


def test_rules_endpoints(client):
    rules = client.get("/api/rules", headers=GUEST).json()
    assert len(rules) == 9
    rule = {
        "name": "Mutfak sabah",
        "trigger": {"time": "06:30"},
        "actions": [{"type": "set", "device_id": "light-mutfak", "attribute": "power", "value": True}],
    }
    assert client.post("/api/rules", json=rule, headers=GUEST).status_code == 403
    r = client.post("/api/rules", json=rule, headers=MEMBER)
    assert r.status_code == 201
    rid = r.json()["id"]
    assert client.post(f"/api/rules/{rid}/run", headers=MEMBER).json()["errors"] == []
    assert client.get("/api/devices/light-mutfak", headers=MEMBER).json()["state"]["power"] is True
    assert client.patch(f"/api/rules/{rid}/enabled", json={"enabled": False}, headers=MEMBER).json()["enabled"] is False
    assert client.put(f"/api/rules/{rid}", json={"name": "Yeni"}, headers=MEMBER).json()["name"] == "Yeni"
    assert client.get("/api/rules/log", headers=MEMBER).json()[0]["rule_id"] == rid
    assert client.delete(f"/api/rules/{rid}", headers=MEMBER).status_code == 204
    client.post(
        "/api/simulate/sensor", json={"device_id": "motion-giris", "attribute": "motion", "value": True}, headers=ADMIN
    )
    sun = client.get("/api/sun", headers=GUEST).json()
    assert {"sunrise", "sunset", "is_dark"} <= set(sun)
    timers = client.get("/api/timers", headers=GUEST).json()
    assert timers[0]["key"] == "rule:night-entry-light:2"
    assert client.delete("/api/timers/rule:night-entry-light:2", headers=GUEST).status_code == 403
    assert client.delete("/api/timers/rule:night-entry-light:2", headers=MEMBER).json() == {"cancelled": True}
    invalid = client.post(
        "/api/rules",
        json={"name": "x", "trigger": {"time": "99:99"}, "actions": [{"type": "notify", "message": "a"}]},
        headers=MEMBER,
    )
    assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "RULE_PARSE_ERROR"


def test_energy_endpoints(client):
    modes = client.get("/api/energy/modes", headers=GUEST).json()
    assert [m["key"] for m in modes] == ["comfort", "eco", "away", "night"]
    assert client.post("/api/energy/mode", json={"mode": "night"}, headers=GUEST).json()["mode"] == "night"
    assert client.post("/api/energy/mode", json={"mode": "x"}, headers=GUEST).status_code == 422
    report = client.get("/api/energy/report", headers=GUEST).json()
    assert report["mode"] == "night" and "by_room" in report
    client.container.tick()
    assert len(client.get("/api/energy/history", headers=GUEST).json()) >= 1
    assert "today_kwh" in report["measured"]


def test_security_flow(client):
    assert client.get("/api/security", headers=GUEST).json()["mode"] == "disarmed"
    assert client.post("/api/security/arm", json={"mode": "away", "pin": "1234"}, headers=GUEST).status_code == 403
    assert client.post("/api/security/arm", json={"mode": "away", "pin": "0000"}, headers=MEMBER).status_code == 403
    r = client.post("/api/security/arm", json={"mode": "away", "pin": "1234"}, headers=MEMBER)
    assert r.json()["mode"] == "armed_away"
    assert client.post("/api/security/arm", json={"mode": "x", "pin": "1"}, headers=MEMBER).status_code == 422
    client.post(
        "/api/simulate/sensor", json={"device_id": "contact-front", "attribute": "open", "value": True}, headers=ADMIN
    )
    assert client.get("/api/security", headers=MEMBER).json()["mode"] == "triggered"
    assert client.post("/api/security/arm", json={"mode": "home", "pin": "1234"}, headers=MEMBER).status_code == 409
    assert client.post("/api/security/disarm", json={"pin": "1234"}, headers=MEMBER).json()["mode"] == "disarmed"
    for _ in range(3):
        client.post("/api/security/disarm", json={"pin": "9"}, headers=MEMBER)
    assert client.post("/api/security/disarm", json={"pin": "1234"}, headers=MEMBER).status_code == 423
    assert client.post("/api/security/reset-lockout", headers=ADMIN).status_code == 200
    assert (
        client.post("/api/security/pin", json={"old_pin": "1234", "new_pin": "4321"}, headers=ADMIN).status_code == 204
    )


def test_notifications_users_dashboard(client):
    client.post(
        "/api/simulate/sensor", json={"device_id": "smoke-mutfak", "attribute": "smoke", "value": True}, headers=ADMIN
    )
    n = client.get("/api/notifications", headers=GUEST).json()
    assert n["unread"] >= 2 and n["items"][0]["severity"] in ("critical", "info", "warning")
    assert client.get("/api/devices/lock-front", headers=GUEST).json()["state"]["locked"] is False
    assert client.post("/api/notifications/read", headers=GUEST).json()["marked"] >= 2
    sent = client.post(
        "/api/notifications", json={"title": "T", "message": "M", "severity": "critical"}, headers=MEMBER
    )
    assert "sms" in sent.json()["delivered_via"]
    assert client.get("/api/users", headers=MEMBER).status_code == 403
    u = client.post("/api/users", json={"name": "Zeynep", "role": "guest"}, headers=ADMIN).json()
    assert client.get("/api/me", headers={"Authorization": f"Bearer {u['token']}"}).json()["name"] == "Zeynep"
    assert len(client.get("/api/users", headers=ADMIN).json()) == 4
    assert client.delete(f"/api/users/{u['id']}", headers=ADMIN).status_code == 204
    dash = client.get("/api/dashboard", headers=GUEST).json()
    assert dash["device_count"] == 24 and dash["security"]["mode"] == "triggered"


def test_websocket_streams_events(client):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws?token=bad") as ws:
        ws.receive_json()
    with client.websocket_connect("/ws?token=guest-token") as ws:
        hello = ws.receive_json()
        assert hello["topic"] == "hello" and hello["role"] == "guest"
        client.post("/api/devices/light-banyo/control", json={"attribute": "power", "value": True}, headers=GUEST)
        msg = ws.receive_json()
        assert msg["topic"] == "device.state_changed" and msg["device_id"] == "light-banyo"
