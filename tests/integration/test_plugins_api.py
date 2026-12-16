"""Eklenti türlü cihazın uçtan uca yaşam döngüsü: API, kurallar, kalıcılık, eklenti kaldırma."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "plugins" / "smarthome-air-purifier"
ADMIN = {"Authorization": "Bearer admin-token"}
PLUGIN = "smarthome_air_purifier:register"


@pytest.fixture(autouse=True)
def example_on_path(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLE))


def _client(db: str = "", plugins: str = PLUGIN) -> TestClient:
    return TestClient(create_app(build_container(SettingsData(simulation=False, db_path=db, plugins=plugins))))


def test_plugin_device_through_the_api():
    with _client() as c:
        assert c.get("/api/plugins", headers=ADMIN).json()["plugins"][0]["device_types"] == ["air_purifier"]
        r = c.post("/api/devices", json={"type": "air_purifier", "name": "Hava", "room_id": "salon"}, headers=ADMIN)
        assert r.status_code == 201, r.text
        dev = r.json()["id"]
        r = c.post(f"/api/devices/{dev}/control", json={"attribute": "fan_speed", "value": 2}, headers=ADMIN)
        assert r.status_code == 200
        bad = c.post(f"/api/devices/{dev}/control", json={"attribute": "fan_speed", "value": 9}, headers=ADMIN)
        assert bad.status_code == 422  # eklentinin AttributeSpec sınırı çekirdek doğrulamasıyla uygulanır
        ro = c.post(f"/api/devices/{dev}/control", json={"attribute": "pm25", "value": 1}, headers=ADMIN)
        assert ro.status_code in (400, 422)

        rule = {
            "name": "Alarmda hava temizleyiciyi kapat",
            "trigger": {"event": "security.alarm_triggered"},
            "actions": [{"type": "set", "device_id": dev, "attribute": "power", "value": False}],
        }
        assert c.post("/api/rules", json=rule, headers=ADMIN).status_code == 201


def test_removed_plugin_leaves_device_dormant_not_crashing(tmp_path):
    db = str(tmp_path / "home.db")
    with _client(db) as c:
        dev = c.post("/api/devices", json={"type": "air_purifier", "name": "Hava"}, headers=ADMIN).json()["id"]
        c.post(f"/api/devices/{dev}/control", json={"attribute": "fan_speed", "value": 3}, headers=ADMIN)

    with _client(db, plugins="") as c:  # eklenti kaldırıldı → uygulama yine açılır
        body = c.get("/api/plugins", headers=ADMIN).json()
        assert body["dormant_devices"] == [{"id": dev, "type": "air_purifier", "name": "Hava"}]
        assert c.get(f"/api/devices/{dev}", headers=ADMIN).status_code == 404

    with _client(db) as c:  # eklenti geri geldi → cihaz durumuyla döner
        assert c.get(f"/api/devices/{dev}", headers=ADMIN).json()["state"]["fan_speed"] == 3


def test_broken_plugin_does_not_prevent_startup():
    with _client(plugins="yok_boyle:register," + PLUGIN) as c:
        plugins = {p["target"]: p for p in c.get("/api/plugins", headers=ADMIN).json()["plugins"]}
        assert plugins["yok_boyle:register"]["status"] == "error"
        assert plugins[PLUGIN]["status"] == "ok"
        assert c.get("/api/health").status_code == 200
