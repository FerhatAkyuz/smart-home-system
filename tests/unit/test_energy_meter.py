from datetime import datetime, timedelta

import pytest

from smarthome.application.energy.meter import EnergyMeter
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container
from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore


class Clock:
    def __init__(self, now=datetime(2026, 12, 13, 12, 0)):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def quiet_home(env):
    """Tüm cihazları sıfıra yakın tüketime çeker, yalnızca priz yükü kalır."""
    env.devices.set_attribute("thermo", "mode", "off")


class TestEnergyMeter:
    def test_integrates_power_over_time(self, env):
        quiet_home(env)
        clock = Clock()
        meter = EnergyMeter(env.devices, InMemoryKeyValueStore(), clock=clock, max_gap_seconds=10_000)
        base_w = sum(d.power_consumption_watts() for d in env.devices.list())
        env.devices.get("plug-tv").update_load(1000)
        env.devices.set_attribute("plug-tv", "power", True)
        meter.update()
        clock.advance(3600)  # 1 saat
        meter.update()
        expected_kwh = (base_w - 0.4 + 1000) / 1000  # priz beklemeden 1000 W'a çıktı
        assert meter.today_kwh() == pytest.approx(expected_kwh, rel=1e-6)
        assert meter.device_kwh(top=1)[0]["id"] == "plug-tv"
        assert meter.device_kwh(top=1)[0]["today_kwh"] == pytest.approx(1.0)

    def test_uses_power_at_start_of_interval(self, env):
        quiet_home(env)
        clock = Clock()
        meter = EnergyMeter(env.devices, InMemoryKeyValueStore(), clock=clock, max_gap_seconds=10_000)
        meter.update()
        env.devices.get("plug-tv").update_load(2000)
        env.devices.set_attribute("plug-tv", "power", True)  # aralığın SONUNDA açıldı
        clock.advance(1800)
        meter.update()
        tv = next(r for r in meter.device_kwh() if r["id"] == "plug-tv")
        assert tv["today_kwh"] == pytest.approx(0.4 * 0.5 / 1000)  # yalnızca bekleme gücü sayıldı

    def test_gap_is_capped_and_day_rollover(self, env):
        clock = Clock(datetime(2026, 12, 13, 23, 59, 50))
        meter = EnergyMeter(env.devices, InMemoryKeyValueStore(), clock=clock, max_gap_seconds=30)
        meter.update()
        clock.advance(5)
        meter.update()
        before_midnight = meter.today_kwh()
        assert before_midnight > 0
        prev_w = sum(d.power_consumption_watts() for d in env.devices.list())  # aralık boyunca geçerli güç
        clock.advance(3600)  # uyku: 1 saatlik boşluk → en fazla 30 sn sayılır, gün değişti
        meter.update()
        assert meter.day == "2026-12-14"
        # 30 sn'lik üst sınır gece yarısında bölünür: 5 sn eski güne, 25 sn yeni güne
        assert meter.today_kwh() == pytest.approx(prev_w * 25 / 3600 / 1000, rel=1e-6)
        # geçmiş 4 haneye yuvarlanır
        assert meter.daily_kwh["2026-12-13"] == pytest.approx(before_midnight + prev_w * 5 / 3600 / 1000, abs=1e-4)
        assert meter.total_kwh() == pytest.approx(before_midnight + prev_w * 5 / 3600 / 1000 + meter.today_kwh())

    def test_persists_and_restores(self, env):
        store, clock = InMemoryKeyValueStore(), Clock()
        m1 = EnergyMeter(env.devices, store, clock=clock)
        m1.update()
        clock.advance(10)
        m1.update()
        m1.persist()
        m2 = EnergyMeter(env.devices, store, clock=clock)
        assert m2.total_kwh() == pytest.approx(m1.total_kwh())
        assert m2.today_kwh() == pytest.approx(m1.today_kwh())
        m2.reset()
        assert EnergyMeter(env.devices, store, clock=clock).total_kwh() == 0

    def test_projection_needs_data(self, env):
        clock = Clock()
        meter = EnergyMeter(env.devices, InMemoryKeyValueStore(), clock=clock)
        assert meter.projected_daily_kwh() is None
        meter.update()
        clock.advance(120)
        meter.update()
        assert meter.projected_daily_kwh() > meter.today_kwh()


def test_report_uses_measurement_via_heartbeat():
    clock = Clock()
    c = build_container(SettingsData(simulation=False), clock=clock)
    for _ in range(3):
        c.tick()
        clock.advance(20)
    report = c.facade.energy_report()
    m = report["measured"]
    assert m["today_kwh"] > 0 and m["by_device"]
    assert report["estimated_daily_kwh"] == pytest.approx(m["projected_daily_kwh"], abs=1e-3)
