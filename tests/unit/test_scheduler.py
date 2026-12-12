from datetime import datetime, timedelta

import pytest

from smarthome.application.event_bus import EventBus
from smarthome.application.scheduler import Scheduler
from smarthome.domain.exceptions import InvalidValueError
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 13, 23, 0, 0)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


class TestScheduler:
    def test_runs_jobs_when_due(self):
        clock, done = Clock(), []
        s = Scheduler(EventBus(), clock)
        s.schedule("a", 10, lambda: done.append("a"), "A işi")
        s.schedule("b", 5, lambda: done.append("b"))
        assert [p["key"] for p in s.pending()] == ["b", "a"]
        assert s.pending()[0]["seconds_remaining"] == 5
        clock.advance(5)
        assert s.tick() == 1 and done == ["b"]
        clock.advance(5)
        s.tick()
        assert done == ["b", "a"] and s.pending() == [] and s.executed == 2

    def test_same_key_restarts_timer(self):
        clock, done = Clock(), []
        s = Scheduler(EventBus(), clock)
        s.schedule("off", 10, lambda: done.append(1))
        clock.advance(8)
        s.schedule("off", 10, lambda: done.append(2))  # hareket tekrar → süre sıfırlandı
        clock.advance(8)
        s.tick()
        assert done == []
        clock.advance(2)
        s.tick()
        assert done == [2]

    def test_cancel_and_failures_are_isolated(self):
        clock, done = Clock(), []
        s = Scheduler(EventBus(), clock)
        s.schedule("rule:x:0", 1, lambda: 1 / 0)
        s.schedule("rule:x:1", 1, lambda: done.append("ok"))
        s.schedule("other", 1, lambda: done.append("other"))
        assert s.cancel("other") and not s.cancel("other")
        clock.advance(1)
        s.tick()
        assert done == ["ok"] and s.failures == 1
        s.schedule("rule:y:0", 1, lambda: None)
        assert s.cancel_prefix("rule:y:") == 1
        with pytest.raises(InvalidValueError):
            s.schedule("z", -1, lambda: None)

    def test_clock_events_independent_of_simulation(self):
        clock = Clock()
        bus = EventBus()
        ticks = []
        bus.subscribe("clock.ticked", ticks.append)
        s = Scheduler(bus, clock)
        s.tick()
        s.tick()
        clock.advance(60)
        s.tick()
        assert [t.hhmm for t in ticks] == ["23:00", "23:01"]


class TestDelayedRuleActions:
    def test_motion_light_turns_off_after_inactivity_and_retrigger_extends(self):
        clock = Clock()
        c = build_container(SettingsData(simulation=False), clock=clock)
        c.devices.report("motion-giris", "motion", True)
        light = c.devices.get("light-giris")
        assert light.get("power")
        timers = c.facade.list_timers()
        assert timers[0]["key"] == "rule:night-entry-light:2" and timers[0]["seconds_remaining"] == 120
        clock.advance(100)
        c.devices.report("motion-giris", "motion", False)
        c.devices.report("motion-giris", "motion", True)  # yeni hareket → süre sıfırlanır
        clock.advance(100)
        c.tick()
        assert light.get("power") is True
        clock.advance(20)
        c.tick()
        assert light.get("power") is False

    def test_deleting_rule_cancels_its_timers(self):
        clock = Clock()
        c = build_container(SettingsData(simulation=False), clock=clock)
        c.devices.report("motion-giris", "motion", True)
        c.facade.delete_rule("night-entry-light")
        assert c.facade.list_timers() == []

    def test_delay_validation(self):
        c = build_container(SettingsData(simulation=False))
        for bad in (-1, 90000, "5", True):
            with pytest.raises(InvalidValueError):
                c.facade.create_rule(
                    {
                        "name": "x",
                        "trigger": {"time": "07:00"},
                        "actions": [{"type": "notify", "message": "m", "delay_seconds": bad}],
                    }
                )
