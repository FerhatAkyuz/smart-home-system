"""Tatil modu: saf planlayıcı ve VacationService davranışı."""

from datetime import datetime

import pytest

from smarthome.application.vacation import VacationService
from smarthome.domain.events import ClockTicked
from smarthome.domain.exceptions import DeviceNotFoundError, InvalidValueError
from smarthome.domain.vacation import Interval, desired_on, parse_hhmm, plan_evening
from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore

DAY = "2026-12-16"
LIGHTS = ["light-salon", "light-mutfak", "light-yatak"]


class TestPlanner:
    def test_same_day_same_plan_next_day_different(self):
        a = plan_evening(DAY, LIGHTS, 18 * 60, 23 * 60 + 30)
        assert a == plan_evening(DAY, list(reversed(LIGHTS)), 18 * 60, 23 * 60 + 30)
        days = [plan_evening(f"2026-12-{d:02d}", LIGHTS, 18 * 60, 23 * 60 + 30) for d in range(1, 8)]
        assert len({repr(p) for p in days}) > 1

    def test_intervals_stay_inside_window(self):
        plan = plan_evening(DAY, LIGHTS, 1000, 1400)
        for intervals in plan.values():
            for i in intervals:
                assert 1000 <= i.start < i.end <= 1400

    def test_tiny_window_still_lights_something(self):
        plan = plan_evening(DAY, LIGHTS, 1000, 1005)
        assert any(plan.values())

    def test_invalid_window(self):
        with pytest.raises(ValueError):
            plan_evening(DAY, LIGHTS, 1300, 1200)

    def test_desired_on_and_helpers(self):
        plan = {"a": [Interval(10, 20)], "b": [Interval(15, 30)]}
        assert desired_on(plan, 9) == set()
        assert desired_on(plan, 15) == {"a", "b"}
        assert desired_on(plan, 20) == {"b"}
        assert parse_hhmm("23:30") == 1410
        assert Interval(1110, 1170).to_dict() == {"on": "18:30", "off": "19:30"}


def _tick(env, minute: int) -> None:
    env.bus.publish(ClockTicked(hhmm=f"{minute // 60:02d}:{minute % 60:02d}", weekday=2, date=DAY))


@pytest.fixture
def vacation(env):
    occupied = {"value": False}
    service = VacationService(
        env.devices,
        InMemoryKeyValueStore(),
        env.bus,
        occupied=lambda: occupied["value"],
        clock=lambda: datetime(2026, 12, 16, 12, 0),
        sunset_minute=lambda day: 17 * 60,
    )
    service.occupied = occupied
    return service


def _first_on_minute(service, device_id: str) -> tuple[int, int]:
    plan = plan_evening(DAY, service.status()["lights"], 17 * 60, parse_hhmm(service.end))
    interval = plan[device_id][0]
    return interval.start, interval.end


class TestVacationService:
    def test_disabled_by_default_does_nothing(self, env, vacation):
        for m in range(17 * 60, 24 * 60, 7):
            _tick(env, m)
        assert not any(env.devices.get(d).get("power") for d in LIGHTS)

    def test_follows_plan_and_cleans_up(self, env, vacation):
        vacation.configure(True)
        start, end = _first_on_minute(vacation, "light-salon")
        _tick(env, start)
        assert env.devices.get("light-salon").get("power") is True
        assert "light-salon" in vacation.status()["managed"]
        _tick(env, end)
        assert env.devices.get("light-salon").get("power") is False

    def test_manual_light_is_never_switched_off(self, env, vacation):
        vacation.configure(True)
        start, end = _first_on_minute(vacation, "light-salon")
        env.devices.set_attribute("light-salon", "power", True)  # kullanıcı yaktı
        _tick(env, start)
        _tick(env, end)
        assert env.devices.get("light-salon").get("power") is True
        assert "light-salon" not in vacation.status()["managed"]

    def test_turning_off_releases_managed_lights(self, env, vacation):
        vacation.configure(True)
        start, _ = _first_on_minute(vacation, "light-salon")
        _tick(env, start)
        vacation.configure(False)
        assert env.devices.get("light-salon").get("power") is False
        assert vacation.status()["managed"] == []

    def test_pauses_when_someone_is_home(self, env, vacation):
        vacation.configure(True)
        start, _ = _first_on_minute(vacation, "light-salon")
        _tick(env, start)
        vacation.occupied["value"] = True
        _tick(env, start + 1)
        assert env.devices.get("light-salon").get("power") is False

    def test_configuration_validation(self, env, vacation):
        with pytest.raises(InvalidValueError):
            vacation.configure(True, lights=["thermo"])
        with pytest.raises(DeviceNotFoundError):
            vacation.configure(True, lights=["yok"])
        with pytest.raises(InvalidValueError):
            vacation.configure(True, end="25:99")
        status = vacation.configure(True, end="22:00", lights=["light-salon"], only_when_away=False)
        assert status["lights"] == ["light-salon"] and status["end"] == "22:00"
        assert vacation.plan()["window"] == {"start": "17:00", "end": "22:00"}
