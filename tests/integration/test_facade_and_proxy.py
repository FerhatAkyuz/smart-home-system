"""Facade + Proxy + tüm alt sistemlerin birlikte çalıştığı entegrasyon testleri."""

from datetime import datetime

import pytest

from smarthome.application.access import AuthorizationProxy
from smarthome.domain.exceptions import (
    AuthenticationError,
    InvalidValueError,
    PermissionDeniedError,
)
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container


@pytest.fixture
def c():
    clock = {"now": datetime(2026, 12, 13, 23, 0)}
    container = build_container(
        SettingsData(exit_delay_seconds=0, entry_delay_seconds=0, utc_offset_hours=3),
        clock=lambda: clock["now"],
        simulator_seed=7,
    )
    container.clock = clock
    return container


def as_user(c, token):
    return AuthorizationProxy(c.facade, c.facade.authenticate(token))


class TestAuthentication:
    def test_tokens(self, c):
        assert c.facade.authenticate("admin-token").name == "Ferhat"
        with pytest.raises(AuthenticationError):
            c.facade.authenticate("yanlış")
        with pytest.raises(AuthenticationError):
            c.facade.authenticate(None)


class TestProxy:
    def test_guest_can_control_lights_but_not_locks(self, c):
        guest = as_user(c, "guest-token")
        guest.control_device("light-mutfak", "power", True)
        assert c.devices.get("light-mutfak").get("power")
        with pytest.raises(PermissionDeniedError):
            guest.control_device("lock-front", "locked", False)
        with pytest.raises(PermissionDeniedError):
            guest.arm_security("away", "1234")
        with pytest.raises(PermissionDeniedError):
            guest.create_rule({})
        assert guest.list_devices()  # VIEW serbest

    def test_member_cannot_manage_users_or_devices(self, c):
        member = as_user(c, "member-token")
        member.control_device("lock-front", "locked", False)
        with pytest.raises(PermissionDeniedError):
            member.list_users()
        with pytest.raises(PermissionDeniedError):
            member.add_device("light", "Yeni", "salon")

    def test_actor_is_injected_into_history(self, c):
        as_user(c, "member-token").control_device("light-banyo", "power", True)
        assert c.facade.command_history()["items"][0]["actor"] == "Aile Üyesi"

    def test_non_callable_attributes_pass_through(self, c):
        assert as_user(c, "guest-token").home_name == "Akıllı Evim"


class TestFacadeScenarios:
    def test_device_lifecycle(self, c):
        admin = as_user(c, "admin-token")
        d = admin.add_device("light", " Garaj Lambası ", "salon", "lumi")
        assert d["vendor"] == "lumi" and d["name"] == "Garaj Lambası"
        assert admin.update_device(d["id"], name="Yeni Ad", room_id="mutfak")["room_id"] == "mutfak"
        admin.remove_device(d["id"])
        with pytest.raises(InvalidValueError):
            admin.add_device("light", " ", "salon")
        assert admin.device_details("light-salon")["vendor"] == "lumi"
        assert admin.device_catalog()

    def test_undo_redo_through_facade(self, c):
        admin = as_user(c, "admin-token")
        admin.control_device("light-banyo", "power", True)
        admin.undo()
        assert not c.devices.get("light-banyo").get("power")
        admin.redo()
        assert c.devices.get("light-banyo").get("power")
        h = admin.command_history()
        assert h["can_undo"] and not h["can_redo"]
        guest = as_user(c, "guest-token")
        assert guest.command_history()["can_undo"] is False  # kullanıcıya özel

    def test_rooms_and_tree(self, c):
        admin = as_user(c, "admin-token")
        room = admin.create_room("Garaj", "Zemin Kat", "🚗")
        assert room["id"] == "garaj"
        assert any(r["id"] == "garaj" and r["device_count"] == 0 for r in admin.list_rooms())
        tree = admin.home_tree()
        assert tree["kind"] == "home" and tree["device_count"] == 24
        admin.delete_room("garaj")
        with pytest.raises(InvalidValueError):
            admin.create_room("")

    def test_scenes(self, c):
        admin = as_user(c, "admin-token")
        admin.activate_scene("good-night")
        assert not any(d.get("power") for d in c.devices.list(device_type="light"))
        assert c.devices.get("lock-front").get("locked")
        scene = admin.create_scene(
            "Okuma", [{"device_id": "light-salon-lambader", "attribute": "brightness", "value": 80}], icon="📖"
        )
        cap = admin.capture_scene("Anlık", ["light-salon", "thermo-salon"])
        assert {a["device_id"] for a in cap["actions"]} == {"light-salon", "thermo-salon"}
        dup = admin.duplicate_scene(scene["id"], "Okuma 2")
        admin.delete_scene(dup["id"])
        assert len(admin.list_scenes()) == 6

    def test_rules_via_facade(self, c):
        admin = as_user(c, "admin-token")
        rule = admin.create_rule(
            {"name": "Test", "trigger": {"time": "08:00"}, "actions": [{"type": "energy_mode", "mode": "eco"}]}
        )
        admin.run_rule(rule["id"])
        assert c.energy.current_mode == "eco"
        assert admin.set_rule_enabled(rule["id"], False)["enabled"] is False
        assert admin.update_rule(rule["id"], {"cooldown_seconds": 30})["cooldown_seconds"] == 30
        assert admin.rule_log()[0]["rule_id"] == rule["id"]
        admin.delete_rule(rule["id"])

    def test_night_entry_rule_end_to_end(self, c):
        c.devices.report("motion-giris", "motion", True)
        light = c.devices.get("light-giris")
        assert light.get("power") and light.get("brightness") == 25

    def test_security_flow_with_panic_scene(self, c):
        member = as_user(c, "member-token")
        member.arm_security("away", "1234")
        c.devices.report("motion-salon", "motion", True)
        assert member.security_status()["mode"] == "triggered"
        assert c.devices.get("camera-bahce").get("recording")  # panik sahnesi
        assert all(d.get("power") for d in c.devices.list(device_type="light"))
        notes = member.notifications()
        assert notes["unread"] >= 2 and "Channel(sms)" in notes["chain"]
        assert c.channels["sms"].outbox
        member.disarm_security("1234")
        assert member.mark_notifications_read()["marked"] >= 2
        with pytest.raises(InvalidValueError):
            member.arm_security("moon", "1234")

    def test_admin_security_management(self, c):
        admin = as_user(c, "admin-token")
        admin.change_security_pin("1234", "9999")
        admin.arm_security("home", "9999")
        assert admin.reset_security_lockout()["mode"] == "armed_home"

    def test_energy_and_dashboard(self, c):
        admin = as_user(c, "admin-token")
        assert admin.set_energy_mode("away")["changes"] > 0
        assert admin.energy_report()["mode"] == "away"
        assert next(m for m in admin.energy_modes() if m["active"])["key"] == "away"
        dash = admin.dashboard()
        assert dash["lights_on"] == 0 and dash["device_count"] == 24 and dash["active_rules"] == 9
        c.tick()
        assert admin.energy_history()
        assert admin.recent_events(5)

    def test_users_and_notifications(self, c):
        admin = as_user(c, "admin-token")
        u = admin.create_user("Ayşe", "member")
        assert u["token"] and c.facade.authenticate(u["token"]).name == "Ayşe"
        assert len(admin.list_users()) == 4
        admin.delete_user(u["id"])
        with pytest.raises(InvalidValueError):
            admin.delete_user(u["id"])
        with pytest.raises(InvalidValueError):
            admin.create_user("x", "king")
        with pytest.raises(InvalidValueError):
            admin.create_user(" ", "guest")
        n = admin.send_notification("Merhaba", "Test", "warning")
        assert "push" in n["delivered_via"]


def test_alarm_delays_through_container_heartbeat():
    from datetime import timedelta

    clock = {"now": datetime(2026, 12, 13, 12, 0)}
    c = build_container(
        SettingsData(exit_delay_seconds=10, entry_delay_seconds=5, utc_offset_hours=3), clock=lambda: clock["now"]
    )
    admin = as_user(c, "admin-token")
    assert admin.arm_security("away", "1234")["mode"] == "arming"
    clock["now"] += timedelta(seconds=10)
    c.tick()
    assert admin.security_status()["mode"] == "armed_away"
    c.devices.report("motion-salon", "motion", True)
    status = admin.security_status()
    assert status["mode"] == "pending" and status["seconds_remaining"] == 5
    assert admin.notifications()["items"][0]["title"] == "⏳ Giriş algılandı"
    clock["now"] += timedelta(seconds=5)
    c.tick()
    assert admin.security_status()["mode"] == "triggered"
    assert c.devices.get("camera-bahce").get("recording")  # panik sahnesi gecikmeden sonra
