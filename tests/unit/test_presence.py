"""Varlık takibi: Household aggregate, PresenceService ve AutoArmPolicy."""

from datetime import datetime

import pytest

from smarthome.application.event_bus import EventBus
from smarthome.application.presence import AutoArmPolicy, PresenceService
from smarthome.application.security import SecurityService
from smarthome.domain.events import HomeOccupancyChanged, PresenceChanged
from smarthome.domain.exceptions import InvalidValueError, ResidentNotFoundError
from smarthome.domain.presence import Household, Resident
from smarthome.domain.security import SecurityMode, SecuritySystem
from smarthome.domain.users import Role, User
from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore, InMemoryUserRepository

NOW = datetime(2026, 12, 16, 8, 0)


def _household() -> Household:
    return Household([Resident("u1", "Ferhat"), Resident("u2", "Ayşe")])


class TestHousehold:
    def test_last_person_leaving_empties_home(self):
        h = _household()
        first = h.update("u1", False, "geofence", NOW)
        assert [type(e) for e in first] == [PresenceChanged]
        assert h.occupied
        last = h.update("u2", False, "wifi", NOW)
        assert [type(e) for e in last] == [PresenceChanged, HomeOccupancyChanged]
        assert last[1].occupied is False and last[1].last_user_id == "u2"
        assert not h.occupied and h.home_count == 0

    def test_first_arrival_occupies_home(self):
        h = _household()
        h.update("u1", False, "manual", NOW)
        h.update("u2", False, "manual", NOW)
        events = h.update("u1", True, "geofence", NOW)
        assert events[-1] == HomeOccupancyChanged(
            occupied=True,
            residents_home=1,
            last_user_id="u1",
            event_id=events[-1].event_id,
            occurred_at=events[-1].occurred_at,
        )

    def test_repeated_report_is_idempotent(self):
        h = _household()
        assert h.update("u1", True, "manual", NOW) == []

    def test_unknown_resident_and_source_are_rejected(self):
        h = _household()
        with pytest.raises(ResidentNotFoundError):
            h.update("ghost", False, "manual", NOW)
        with pytest.raises(InvalidValueError):
            h.update("u1", False, "telepati", NOW)

    def test_resident_roundtrip(self):
        r = Resident("u1", "Ferhat", home=False, since=NOW, source="wifi")
        assert Resident.from_dict(r.to_dict()) == r


def _services(auto_arm: bool = True, exit_delay: int = 0):
    bus, store, users = EventBus(), InMemoryKeyValueStore(), InMemoryUserRepository()
    for uid, name, role in (("u1", "Ferhat", Role.ADMIN), ("u2", "Ayşe", Role.MEMBER), ("g", "Misafir", Role.GUEST)):
        user, _ = User.create(uid, name, role)
        users.save(user)
    security = SecurityService(
        SecuritySystem(pin="1234", exit_delay_seconds=exit_delay, entry_delay_seconds=0, clock=lambda: NOW), bus
    )
    presence = PresenceService(store, users, bus, clock=lambda: NOW)
    policy = AutoArmPolicy(security, bus, enabled=auto_arm)
    return presence, security, policy, store, users, bus


class TestPresenceService:
    def test_guests_are_not_residents(self):
        presence, *_ = _services()
        assert {r["user_id"] for r in presence.status()["residents"]} == {"u1", "u2"}

    def test_state_survives_restart(self):
        presence, _, _, store, users, bus = _services()
        presence.set("u1", False, "geofence")
        reloaded = PresenceService(store, users, bus, clock=lambda: NOW)
        ferhat = reloaded.household.get("u1")
        assert ferhat.home is False and ferhat.source == "geofence"

    def test_disabled_users_are_removed(self):
        presence, _, _, _, users, _ = _services()
        user = users.get("u2")
        user.revoke()
        users.save(user)
        presence.sync_residents()
        assert [r.user_id for r in presence.household.residents] == ["u1"]


class TestAutoArmPolicy:
    def _leave_all(self, presence):
        presence.set("u1", False)
        presence.set("u2", False)

    def test_empty_home_arms_away_without_pin(self):
        presence, security, policy, *_ = _services()
        self._leave_all(presence)
        assert security.system.mode == SecurityMode.ARMED_AWAY
        assert policy.last_action == "armed"

    def test_exit_delay_is_respected(self):
        presence, security, *_ = _services(exit_delay=30)
        self._leave_all(presence)
        assert security.system.mode == SecurityMode.ARMING

    def test_first_arrival_disarms_away_mode(self):
        presence, security, policy, *_ = _services()
        self._leave_all(presence)
        presence.set("u2", True, "geofence")
        assert security.system.mode == SecurityMode.DISARMED
        assert policy.last_action == "disarmed"

    def test_arrival_does_not_silence_a_ringing_alarm(self):
        presence, security, policy, *_ = _services()
        self._leave_all(presence)
        security.system.handle_sensor("contact_sensor", True, "contact-front")
        assert security.system.mode == SecurityMode.TRIGGERED
        presence.set("u1", True)
        assert security.system.mode == SecurityMode.TRIGGERED  # PIN şart
        assert policy.last_action is None

    def test_night_mode_is_not_touched(self):
        presence, security, *_ = _services()
        security.arm("home", "1234")
        self._leave_all(presence)  # zaten kurulu → dokunmaz
        assert security.system.mode == SecurityMode.ARMED_HOME
        presence.set("u1", True)
        assert security.system.mode == SecurityMode.ARMED_HOME

    def test_policy_can_be_disabled(self):
        presence, security, policy, *_ = _services(auto_arm=False)
        self._leave_all(presence)
        assert security.system.mode == SecurityMode.DISARMED and policy.last_action is None


class TestSystemActorTransitions:
    def test_system_disarm_refuses_home_arming(self):
        system = SecuritySystem(pin="1234", exit_delay_seconds=30, clock=lambda: NOW)
        system.arm_home("1234")
        assert system.mode == SecurityMode.ARMING
        assert system.system_disarm() is False
        assert system.mode == SecurityMode.ARMING

    def test_system_arm_only_from_disarmed(self):
        system = SecuritySystem(pin="1234", exit_delay_seconds=0, clock=lambda: NOW)
        system.arm_home("1234")
        assert system.system_arm_away() is False
