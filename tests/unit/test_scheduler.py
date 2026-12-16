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
        c = build_container(SettingsData(simulation=False, utc_offset_hours=3), clock=clock)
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
        c = build_container(SettingsData(simulation=False, utc_offset_hours=3), clock=clock)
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


class TestPersistentTimers:
    def test_tasks_are_persisted_and_restored(self):
        from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore

        clock, store, done = Clock(), InMemoryKeyValueStore(), []
        s1 = Scheduler(EventBus(), clock, store=store)
        s1.register_handler("say", lambda p: done.append(p["msg"]))
        s1.schedule_task("t1", 60, "say", {"msg": "merhaba"}, "selam de")
        s1.schedule("volatile", 60, lambda: done.append("uçucu"))  # fonksiyon: kalıcı değil
        assert set(store.all("timers")) == {"t1"}
        # "Yeniden başlatma": yeni zamanlayıcı aynı depodan yükler
        s2 = Scheduler(EventBus(), clock, store=store)
        s2.register_handler("say", lambda p: done.append(p["msg"]))
        assert s2.restore() == 1 and s2.pending()[0]["persistent"] is True
        clock.advance(60)
        s2.tick()
        assert done == ["merhaba"] and store.all("timers") == {}

    def test_restart_resets_and_cancel_remove_record(self):
        from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore

        clock, store = Clock(), InMemoryKeyValueStore()
        s = Scheduler(EventBus(), clock, store=store)
        s.register_handler("noop", lambda p: None)
        s.schedule_task("a", 10, "noop", {})
        s.schedule_task("a", 50, "noop", {})  # süre sıfırlandı → kayıt güncellendi
        assert store.get("timers", "a")["due_at"].endswith("23:00:50")
        s.schedule("a", 5, lambda: None)  # aynı anahtar uçucu işe döndü → kayıt silinir
        assert store.get("timers", "a") is None
        s.schedule_task("rule:x:0", 5, "noop", {})
        s.schedule_task("rule:x:1", 5, "noop", {})
        assert s.cancel_prefix("rule:x:") == 2 and store.all("timers") == {}
        with pytest.raises(InvalidValueError):
            s.schedule_task("b", 5, "bilinmeyen", {})
        with pytest.raises(InvalidValueError):
            s.schedule_task("b", -5, "noop", {})

    def test_too_late_tasks_are_dropped_and_unknown_kinds_skipped(self):
        from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore

        clock, store, done = Clock(), InMemoryKeyValueStore(), []
        s = Scheduler(EventBus(), clock, store=store, max_lateness_seconds=3600)
        s.register_handler("say", lambda p: done.append(p["m"]))
        s.schedule_task("late", 10, "say", {"m": "geç"})
        s.schedule_task("ok", 10, "say", {"m": "zamanında"})
        store.put("timers", "eski", {"key": "eski", "due_at": clock().isoformat(), "kind": "kaldırılmış"})
        s2 = Scheduler(EventBus(), clock, store=store, max_lateness_seconds=3600)
        s2.register_handler("say", lambda p: done.append(p["m"]))
        assert s2.restore() == 2 and store.get("timers", "eski") is None
        s2.cancel("ok")
        s2.schedule_task("ok", 3 * 3600, "say", {"m": "zamanında"})
        clock.advance(2 * 3600)  # sunucu 2 saat kapalı kaldı
        s2.tick()
        assert done == [] and s2.dropped == 1  # 'late' 2 saat gecikti → atıldı
        clock.advance(3600)
        s2.tick()
        assert done == ["zamanında"]


def test_rule_timer_survives_restart_with_sqlite(tmp_path):
    clock = Clock()
    # İstanbul saati sabit: "gece giriş ışığı" kuralı hava karanlıkken çalışır; sonuç makinenin
    # yerel saat diliminden (CI matrisi UTC+14 dahil) bağımsız olmalı
    settings = SettingsData(simulation=False, db_path=str(tmp_path / "home.db"), utc_offset_hours=3)
    c1 = build_container(settings, clock=clock)
    c1.devices.report("motion-giris", "motion", True)  # ışık açılır, 120 sn'lik kapatma zamanlayıcısı
    assert c1.devices.get("light-giris").get("power") is True
    c1.database.close()  # sunucu kapandı

    clock.advance(30)
    c2 = build_container(settings, clock=clock)  # yeniden başladı
    timers = c2.facade.list_timers()
    assert timers[0]["key"] == "rule:night-entry-light:2" and timers[0]["seconds_remaining"] == 90
    clock.advance(90)
    c2.tick()
    assert c2.devices.get("light-giris").get("power") is False  # ışık açık kalmadı
