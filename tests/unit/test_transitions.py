"""Yumuşak geçiş: eğriler, servis davranışı, elle müdahale ve kalıcılık."""

from datetime import datetime, timedelta

import pytest

from smarthome.application.transitions import TransitionService
from smarthome.domain.exceptions import InvalidValueError
from smarthome.domain.transition import Transition, ease
from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore

T0 = datetime(2026, 12, 16, 6, 45)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: int) -> None:
        self.now += timedelta(seconds=seconds)


class TestCurves:
    def test_endpoints_and_monotonic(self):
        for curve in ("linear", "perceptual"):
            assert ease(0, curve) == 0 and ease(1, curve) == 1
            values = [ease(i / 100, curve) for i in range(101)]
            assert values == sorted(values)
        assert ease(-1, "linear") == 0 and ease(2, "linear") == 1

    def test_perceptual_starts_slowly(self):
        assert ease(0.5, "perceptual") == 0.25 < ease(0.5, "linear")

    def test_value_at_and_roundtrip(self):
        t = Transition("l", "brightness", 1, 100, T0, 900, "linear")
        assert t.value_at(T0) == 1
        assert t.value_at(T0 + timedelta(seconds=450)) == 50  # 1 + 99*0.5 = 50.5 → 50
        assert t.value_at(T0 + timedelta(hours=1)) == 100 and t.done(T0 + timedelta(seconds=900))
        assert Transition.from_dict(t.to_dict()) == t
        zero = Transition("l", "brightness", 10, 0, T0, 0)
        assert zero.progress(T0) == 1.0


@pytest.fixture
def fx(env):
    clock = Clock()
    store = InMemoryKeyValueStore()
    return TransitionService(env.devices, store, clock=clock), clock, store


class TestTransitionService:
    def test_wake_up_light_from_off(self, env, fx):
        service, clock, _ = fx
        lamp = env.devices.get("light-yatak")
        assert lamp.get("power") is False
        service.start("light-yatak", 100, 900)
        assert lamp.get("power") is True and lamp.get("brightness") == 1  # en kısıktan başlar
        clock.advance(450)
        service.tick()
        assert 20 <= lamp.get("brightness") <= 30  # algısal eğri: yarı sürede ~%25
        clock.advance(450)
        service.tick()
        assert lamp.get("brightness") == 100 and service.list() == []

    def test_fade_out_turns_lamp_off(self, env, fx):
        service, clock, _ = fx
        env.devices.set_attribute("light-salon", "power", True)
        service.start("light-salon", 0, 60, curve="linear")
        clock.advance(60)
        service.tick()
        assert env.devices.get("light-salon").get("power") is False

    def test_manual_change_cancels(self, env, fx):
        service, clock, _ = fx
        service.start("light-yatak", 100, 900)
        clock.advance(60)
        service.tick()
        env.devices.set_attribute("light-yatak", "brightness", 40)  # kullanıcı kıstı
        clock.advance(60)
        service.tick()
        assert env.devices.get("light-yatak").get("brightness") == 40
        assert service.cancelled == ["light-yatak:brightness"] and service.list() == []

    def test_manual_off_cancels(self, env, fx):
        service, clock, _ = fx
        service.start("light-yatak", 100, 900)
        env.devices.set_attribute("light-yatak", "power", False)
        clock.advance(30)
        service.tick()
        assert env.devices.get("light-yatak").get("power") is False and service.list() == []

    def test_thermostat_linear_and_float(self, env, fx):
        service, clock, _ = fx
        start = env.devices.get("thermo").get("target_temperature")
        service.start("thermo", start + 4, 100, attribute="target_temperature")
        clock.advance(50)
        service.tick()
        assert env.devices.get("thermo").get("target_temperature") == pytest.approx(start + 2)

    def test_restart_resumes_from_correct_point(self, env, fx):
        service, clock, store = fx
        service.start("light-yatak", 100, 100, curve="linear")
        clock.advance(50)
        resumed = TransitionService(env.devices, store, clock=clock)
        resumed.tick()
        assert env.devices.get("light-yatak").get("brightness") == 50

    def test_new_fade_replaces_old_and_cancel(self, env, fx):
        service, _, _ = fx
        service.start("light-yatak", 100, 900)
        service.start("light-yatak", 30, 900)
        assert [t["target"] for t in service.list()] == [30]
        assert service.cancel("light-yatak") is True and service.cancel("light-yatak") is False

    def test_validation(self, env, fx):
        service, _, _ = fx
        with pytest.raises(InvalidValueError):
            service.start("lock-front", 1, 10, attribute="locked")
        with pytest.raises(InvalidValueError):
            service.start("light-yatak", 100, 99999)
        with pytest.raises(InvalidValueError):
            service.start("light-yatak", 100, 10, curve="zigzag")
        with pytest.raises(InvalidValueError):
            service.start("light-yatak", 150, 10)
