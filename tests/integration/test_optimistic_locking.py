"""İyimser kilitleme: iki kullanıcı aynı cihazı eşzamanlı değiştirdiğinde."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.domain.devices import Light, Thermostat
from smarthome.domain.exceptions import VersionConflictError
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container
from smarthome.infrastructure.persistence.sqlite import SQLiteDatabase

ADMIN = {"Authorization": "Bearer admin-token"}
MEMBER = {"Authorization": "Bearer member-token"}


@pytest.fixture
def client():
    with TestClient(create_app(build_container(SettingsData(simulation=False)))) as c:
        yield c


class TestDomainVersion:
    def test_only_controllable_changes_bump_version(self):
        light = Light("L")
        assert light.version == 0
        light.set_attribute("brightness", 40)  # parlaklık + kanca ile power → 2 yazma
        assert light.version == 2
        light.set_attribute("brightness", 40)  # değişiklik yok
        assert light.version == 2
        t = Thermostat("T")
        t.update_current_temperature(25)  # ölçüm: sürüm değişmez
        assert t.version == 0

    def test_service_rejects_stale_version(self, env):
        v = env.devices.get("light-salon").version
        env.devices.set_attribute("light-salon", "power", True, expected_version=v)
        with pytest.raises(VersionConflictError) as exc:
            env.devices.set_attribute("light-salon", "power", False, expected_version=v)
        assert exc.value.actual == v + 1
        assert env.devices.get("light-salon").get("power") is True  # eski görüntüyle yazılmadı


class TestHttp:
    def test_etag_and_if_match_flow(self, client):
        r = client.get("/api/devices/light-banyo", headers=ADMIN)
        etag = r.headers["ETag"]
        assert etag == f'W/"{r.json()["version"]}"'
        # Üye ve yönetici aynı sürümü görüyor; üye önce yazıyor
        first = client.post(
            "/api/devices/light-banyo/control",
            json={"attribute": "brightness", "value": 30},
            headers={**MEMBER, "If-Match": etag},
        )
        assert first.status_code == 200 and first.headers["ETag"] != etag
        stale = client.post(
            "/api/devices/light-banyo/control",
            json={"attribute": "brightness", "value": 90},
            headers={**ADMIN, "If-Match": etag},
        )
        assert stale.status_code == 412 and stale.json()["error"]["code"] == "VERSION_CONFLICT"
        assert client.get("/api/devices/light-banyo", headers=ADMIN).json()["state"]["brightness"] == 30
        fresh = client.post(
            "/api/devices/light-banyo/control",
            json={"attribute": "brightness", "value": 90},
            headers={**ADMIN, "If-Match": first.headers["ETag"]},
        )
        assert fresh.status_code == 200

    def test_body_field_wildcard_and_bad_header(self, client):
        v = client.get("/api/devices/light-cocuk", headers=ADMIN).json()["version"]
        ok = client.post(
            "/api/devices/light-cocuk/control",
            json={"attribute": "power", "value": True, "expected_version": v},
            headers=ADMIN,
        )
        assert ok.status_code == 200
        stale = client.post(
            "/api/devices/light-cocuk/control",
            json={"attribute": "power", "value": False, "expected_version": v},
            headers=ADMIN,
        )
        assert stale.status_code == 412
        star = client.post(
            "/api/devices/light-cocuk/control",
            json={"attribute": "power", "value": False},
            headers={**ADMIN, "If-Match": "*"},
        )
        assert star.status_code == 200  # koşulsuz
        bad = client.post(
            "/api/devices/light-cocuk/control",
            json={"attribute": "power", "value": True},
            headers={**ADMIN, "If-Match": "abc"},
        )
        assert bad.status_code == 422

    def test_redo_is_not_blocked_by_its_own_version(self, client):
        v = client.get("/api/devices/light-mutfak", headers=MEMBER).json()["version"]
        client.post(
            "/api/devices/light-mutfak/control",
            json={"attribute": "power", "value": True, "expected_version": v},
            headers=MEMBER,
        )
        assert client.post("/api/history/undo", headers=MEMBER).status_code == 200
        assert client.post("/api/history/redo", headers=MEMBER).status_code == 200


def test_version_persists_and_v11_database_is_migrated(tmp_path):
    path = tmp_path / "v11.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE devices (id TEXT PRIMARY KEY, type TEXT NOT NULL, vendor TEXT NOT NULL, "
        "name TEXT NOT NULL, room_id TEXT, online INTEGER NOT NULL, state TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()
    SQLiteDatabase(path)  # v1.1 şeması → version sütunu eklenir
    cols = [r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(devices)")]
    assert "version" in cols

    settings = SettingsData(simulation=False, db_path=str(tmp_path / "home.db"))
    c1 = build_container(settings)
    c1.facade.control_device("light-banyo", "power", True, actor="t")
    v = c1.devices.get("light-banyo").version
    c1.database.close()
    assert build_container(settings).devices.get("light-banyo").version == v
