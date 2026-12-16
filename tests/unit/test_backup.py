import copy
import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.application.backup import BackupError
from smarthome.domain.exceptions import PermissionDeniedError
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

NIGHT = datetime(2026, 12, 14, 23, 0)


@pytest.fixture
def c():
    return build_container(SettingsData(simulation=False, utc_offset_hours=3), clock=lambda: NIGHT)


def test_export_contains_configuration_but_no_secrets(c):
    data = c.facade.export_backup()
    assert data["format"] == "smarthome-backup" and data["format_version"] == 1
    assert len(data["rooms"]) == 7 and len(data["devices"]) == 24 and len(data["rules"]) == 9
    text = json.dumps(data, ensure_ascii=False)
    assert "token" not in text and "admin-token" not in text and "users" not in data
    assert all("fire_count" not in r for r in data["rules"])


def test_round_trip_to_a_fresh_installation(c, tmp_path):
    c.facade.control_device("light-salon", "color", "#123456", actor="t")
    c.facade.create_room("Garaj")
    c.facade.add_device("light", "Garaj Lambası", "garaj")
    backup = c.facade.export_backup()

    fresh = build_container(SettingsData(simulation=False, seed=False, db_path=str(tmp_path / "new.db")))
    assert fresh.devices.list() == []
    summary = fresh.backup.restore(backup)
    assert summary == {"rooms": 8, "devices": 25, "scenes": 4, "rules": 9, "dry_run": False}
    assert fresh.devices.get("light-salon").get("color") == "#123456"
    assert fresh.devices.get("light-salon").vendor == "lumi"
    assert any(r.id == "garaj" for r in fresh.rooms.list())
    assert {r.id for r in fresh.rules.list()} == {r["id"] for r in backup["rules"]}


def test_dry_run_changes_nothing(c):
    backup = c.facade.export_backup()
    backup["rooms"] = backup["rooms"][:2]
    backup["devices"] = [d for d in backup["devices"] if d["room_id"] in {"salon", "mutfak"}]
    backup["scenes"], backup["rules"] = [], []
    summary = c.facade.restore_backup(backup, dry_run=True)
    assert summary["devices"] < 24 and summary["dry_run"] is True
    assert len(c.devices.list()) == 24


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda b: b.update(format="zip"), "yedeği değil"),
        (lambda b: b.update(format_version=99), "sürümü"),
        (lambda b: b.pop("rules"), "'rules'"),
        (lambda b: b["devices"][0].update(type="robot"), "1. cihaz"),
        (lambda b: b["devices"][0]["state"].update(brightness=900), "en fazla 100"),
        (lambda b: b["devices"].append(copy.deepcopy(b["devices"][0])), "Yinelenen cihaz"),
        (lambda b: b["devices"][0].update(room_id="tavan-arasi"), "odası yedekte yok"),
        (lambda b: b["rooms"].append({"name": "isimsiz"}), "oda kaydı"),
        (
            lambda b: b["scenes"][0]["actions"].append({"device_id": "yok", "attribute": "power", "value": True}),
            "sahnesi geçersiz",
        ),
        (lambda b: b["rules"][0]["actions"].append({"type": "scene", "scene_id": "yok"}), "kural"),
    ],
)
def test_invalid_backup_is_rejected_and_home_is_untouched(c, mutate, message):
    backup = c.facade.export_backup()
    mutate(backup)
    before = {d.id: d.state for d in c.devices.list()}
    with pytest.raises(BackupError, match=message):
        c.facade.restore_backup(backup)
    assert {d.id: d.state for d in c.devices.list()} == before  # ya hep ya hiç


def test_restore_clears_undo_and_rule_timers(c):
    c.devices.report("motion-giris", "motion", True)
    c.facade.control_device("light-banyo", "power", True, actor="Ferhat")
    assert c.facade.list_timers() and c.invoker.can_undo("Ferhat")
    c.facade.restore_backup(c.facade.export_backup())
    assert c.facade.list_timers() == [] and not c.invoker.can_undo("Ferhat")
    assert c.event_log.recent(topic_prefix="system.backup_restored")


def test_only_admin_and_http_download():
    c = build_container(SettingsData(simulation=False))
    from smarthome.application.access import AuthorizationProxy

    with pytest.raises(PermissionDeniedError):
        AuthorizationProxy(c.facade, c.facade.authenticate("member-token")).export_backup()
    with TestClient(create_app(c)) as client:
        r = client.get("/api/backup", headers={"Authorization": "Bearer admin-token"})
        assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
        ok = client.post(
            "/api/backup/restore?dry_run=true", json=r.json(), headers={"Authorization": "Bearer admin-token"}
        )
        assert ok.json()["dry_run"] is True
        bad = client.post("/api/backup/restore", json={"format": "x"}, headers={"Authorization": "Bearer admin-token"})
        assert bad.status_code == 422 and bad.json()["error"]["code"] == "INVALID_BACKUP"
