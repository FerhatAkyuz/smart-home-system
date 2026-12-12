import pytest

from smarthome.domain.devices import DeviceType, Light, MotionSensor, Thermostat
from smarthome.domain.events import AlarmTriggered, SecurityModeChanged
from smarthome.domain.exceptions import (
    InvalidPinError,
    InvalidTransitionError,
    SecurityLockedOutError,
)
from smarthome.domain.home import Room, Zone, build_home_tree, slugify
from smarthome.domain.security import SecurityMode, SecuritySystem
from smarthome.domain.users import Permission, Role, User


class TestComposite:
    def _home(self):
        rooms = [Room.create("Salon"), Room.create("Yatak Odası", floor="1. Kat")]
        l1 = Light("Avize", room_id="salon")
        l1.turn_on()
        t = Thermostat("Termostat", room_id="salon")
        l2 = Light("Başucu", room_id="yatak-odasi")
        orphan = MotionSensor("Depo", room_id="yok")
        return build_home_tree("Evim", rooms, [l1, t, l2, orphan]), l1

    def test_slugify_handles_turkish(self):
        assert slugify("Yatak Odası") == "yatak-odasi"
        assert slugify("Çocuk Odası İki") == "cocuk-odasi-iki"

    def test_tree_structure(self):
        home, _ = self._home()
        assert home.is_composite()
        kinds = [c.kind for c in home.children]
        assert kinds == ["floor", "floor", "room"]  # 2 kat + atanmamış
        assert home.device_count() == 4
        assert home.find("salon").device_count() == 2
        assert home.find("unassigned").device_count() == 1
        assert home.find("does-not-exist") is None

    def test_power_is_aggregated_uniformly(self):
        home, l1 = self._home()
        salon = home.find("salon")
        # Composite: yaprak ve kap aynı arayüz
        assert l1.total_power_watts() == l1.power_consumption_watts()
        assert salon.total_power_watts() == pytest.approx(
            sum(d.power_consumption_watts() for d in salon.iter_devices())
        )
        assert home.total_power_watts() >= salon.total_power_watts()

    def test_devices_of_type_and_tree_dict(self):
        home, _ = self._home()
        assert len(home.devices_of_type(DeviceType.LIGHT)) == 2
        tree = home.to_tree()
        assert tree["kind"] == "home" and tree["device_count"] == 4

    def test_add_remove(self):
        z = Zone("z", "Z")
        light = Light("L")
        z.add(light)
        assert z.device_count() == 1
        z.remove(light)
        assert z.device_count() == 0


class TestSecurityStateMachine:
    def test_initial_state(self):
        s = SecuritySystem()
        assert s.mode == SecurityMode.DISARMED and not s.is_armed

    def test_arm_and_disarm_emit_events(self):
        s = SecuritySystem(pin="4321")
        s.arm_away("4321")
        assert s.mode == SecurityMode.ARMED_AWAY
        s.arm_home("4321")
        assert s.mode == SecurityMode.ARMED_HOME
        s.disarm("4321")
        events = s.pull_events()
        assert [e.new_mode for e in events if isinstance(e, SecurityModeChanged)] == [
            "armed_away",
            "armed_home",
            "disarmed",
        ]

    def test_armed_home_ignores_motion_but_triggers_on_contact(self):
        s = SecuritySystem()
        s.arm_home("1234")
        s.handle_sensor("motion_sensor", True)
        assert s.mode == SecurityMode.ARMED_HOME
        s.handle_sensor("contact_sensor", True, "front-door")
        assert s.mode == SecurityMode.TRIGGERED
        alarms = [e for e in s.pull_events() if isinstance(e, AlarmTriggered)]
        assert alarms and alarms[0].device_id == "front-door"

    def test_armed_away_triggers_on_motion(self):
        s = SecuritySystem()
        s.arm_away("1234")
        s.handle_sensor("motion_sensor", False)  # pasif okuma tetiklemez
        assert s.mode == SecurityMode.ARMED_AWAY
        s.handle_sensor("motion_sensor", True)
        assert s.mode == SecurityMode.TRIGGERED
        assert s.last_alarm_reason

    def test_smoke_triggers_even_when_disarmed(self):
        s = SecuritySystem()
        s.handle_sensor("smoke_detector", True)
        assert s.mode == SecurityMode.TRIGGERED

    def test_disarmed_ignores_intrusion(self):
        s = SecuritySystem()
        s.handle_sensor("motion_sensor", True)
        s.handle_sensor("contact_sensor", True)
        assert s.mode == SecurityMode.DISARMED

    def test_triggered_cannot_be_armed_and_requires_disarm(self):
        s = SecuritySystem()
        s.handle_sensor("smoke_detector", True)
        with pytest.raises(InvalidTransitionError):
            s.arm_away("1234")
        s.handle_sensor("motion_sensor", True)  # yok sayılır
        s.disarm("1234")
        assert s.mode == SecurityMode.DISARMED and s.last_alarm_reason is None

    def test_wrong_pin_lockout(self):
        s = SecuritySystem()
        for _ in range(2):
            with pytest.raises(InvalidPinError):
                s.arm_away("0000")
        with pytest.raises(InvalidPinError):
            s.arm_away("9999")
        assert s.locked_out
        with pytest.raises(SecurityLockedOutError):
            s.arm_away("1234")
        s.admin_reset_lockout()
        s.arm_away("1234")
        assert s.is_armed

    def test_change_pin(self):
        s = SecuritySystem()
        s.change_pin("1234", "567890")
        s.arm_home("567890")
        with pytest.raises(InvalidPinError):
            s.change_pin("567890", "12a")


class TestUsers:
    def test_role_permissions(self):
        admin, _ = User.create("u1", "Ferhat", Role.ADMIN)
        guest, guest_token = User.create("u2", "Misafir", Role.GUEST)
        assert admin.can(Permission.MANAGE_USERS)
        assert guest.can(Permission.CONTROL_DEVICES)
        assert not guest.can(Permission.CONTROL_SECURITY_DEVICES)
        assert "token" not in guest.to_dict() and "token_hash" not in guest.to_dict()
        assert guest_token not in guest.token_hash  # düz metin saklanmaz
        assert guest.verify_token(guest_token) and not guest.verify_token("yanlış")
        assert len(guest_token) >= 32  # rastgele, tahmin edilemez


class TestSecurityDelays:
    """Çıkış (ARMING) ve giriş (PENDING) gecikmeleri."""

    def setup_method(self):
        from datetime import datetime, timedelta

        self.now = datetime(2026, 12, 13, 20, 0, 0)
        self.td = timedelta
        self.s = SecuritySystem(exit_delay_seconds=30, entry_delay_seconds=20, clock=lambda: self.now)

    def advance(self, seconds):
        self.now += self.td(seconds=seconds)
        self.s.tick()

    def test_exit_delay_then_armed(self):
        self.s.arm_away("1234")
        assert self.s.mode == SecurityMode.ARMING
        assert self.s.to_dict()["target_mode"] == "armed_away"
        assert self.s.seconds_remaining() == 30
        self.s.handle_sensor("contact_sensor", True)  # evden çıkarken kapı açıldı
        assert self.s.mode == SecurityMode.ARMING
        self.advance(29)
        assert self.s.mode == SecurityMode.ARMING and self.s.seconds_remaining() == 1
        self.advance(1)
        assert self.s.mode == SecurityMode.ARMED_AWAY
        assert self.s.seconds_remaining() is None

    def test_arming_target_can_change_and_be_cancelled(self):
        self.s.arm_away("1234")
        self.s.arm_home("1234")
        self.advance(30)
        assert self.s.mode == SecurityMode.ARMED_HOME
        self.s.disarm("1234")
        self.s.arm_home("1234")
        self.s.disarm("1234")
        self.advance(60)
        assert self.s.mode == SecurityMode.DISARMED

    def test_entry_delay_disarm_in_time_prevents_alarm(self):
        self.s.arm_away("1234")
        self.advance(30)
        self.s.pull_events()
        self.s.handle_sensor("contact_sensor", True, "front")
        assert self.s.mode == SecurityMode.PENDING and self.s.is_armed
        self.advance(10)
        self.s.disarm("1234")
        assert self.s.mode == SecurityMode.DISARMED
        assert not any(isinstance(e, AlarmTriggered) for e in self.s.pull_events())

    def test_entry_delay_expires_into_alarm(self):
        self.s.arm_home("1234")
        self.advance(30)
        self.s.handle_sensor("contact_sensor", True, "front")
        self.advance(19)
        assert self.s.mode == SecurityMode.PENDING
        self.advance(1)
        assert self.s.mode == SecurityMode.TRIGGERED
        alarm = next(e for e in self.s.pull_events() if isinstance(e, AlarmTriggered))
        assert alarm.device_id == "front"

    def test_smoke_never_waits(self):
        self.s.arm_away("1234")
        self.s.handle_sensor("smoke_detector", True)
        assert self.s.mode == SecurityMode.TRIGGERED
        self.s.disarm("1234")
        self.s.arm_away("1234")
        self.advance(30)
        self.s.handle_sensor("motion_sensor", True)
        self.s.handle_sensor("smoke_detector", True)  # beklemedeyken yangın
        assert self.s.mode == SecurityMode.TRIGGERED
