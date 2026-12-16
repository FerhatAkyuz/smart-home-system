"""Enerji bütçesi: saf hesap, günlük geçmiş, uyarı tekrarı ve otomatik Eko."""

from datetime import datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from smarthome.application.energy.budget import EnergyBudgetService
from smarthome.application.energy.meter import EnergyMeter
from smarthome.domain.budget import BudgetLevel, evaluate_budget
from smarthome.domain.events import EnergyBudgetAlert
from smarthome.domain.exceptions import InvalidValueError
from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore


class TestEvaluateBudget:
    def test_on_track(self):
        s = evaluate_budget("2026-12", 600, 2.0, month_kwh=100, elapsed_days=15.5, days_in_month=31)
        assert s.spent == 200 and s.projected == 400 and s.level == BudgetLevel.OK
        assert s.daily_allowance == pytest.approx(400 / 15.5, abs=0.01)

    def test_projection_triggers_warning_before_overspend(self):
        s = evaluate_budget("2026-12", 600, 2.0, month_kwh=200, elapsed_days=10, days_in_month=31)
        assert s.spent == 400 and s.projected == 1240 and s.level == BudgetLevel.WARNING

    def test_threshold_and_exceeded(self):
        assert evaluate_budget("m", 100, 1, 85, 30, 30, warn_at_percent=80).level == BudgetLevel.WARNING
        exceeded = evaluate_budget("m", 100, 1, 120, 20, 30)
        assert exceeded.level == BudgetLevel.EXCEEDED and exceeded.daily_allowance == 0

    def test_no_projection_in_first_hours(self):
        s = evaluate_budget("m", 100, 1, 5, 0.1, 30)
        assert s.projected is None and s.level == BudgetLevel.OK

    def test_invalid(self):
        with pytest.raises(ValueError):
            evaluate_budget("m", 0, 1, 1, 1, 30)
        with pytest.raises(ValueError):
            evaluate_budget("m", 10, 1, 1, 31, 30)

    @given(
        kwh=st.floats(0, 5000),
        elapsed=st.floats(0.25, 28),
        budget=st.floats(1, 10_000),
        tariff=st.floats(0.1, 10),
    )
    def test_property_levels_are_consistent(self, kwh, elapsed, budget, tariff):
        s = evaluate_budget("m", budget, tariff, kwh, elapsed, 28)
        assert s.projected is not None and s.projected >= s.spent - 0.01  # tahmin geçmişin gerisinde kalamaz
        if s.level == BudgetLevel.OK:
            assert s.spent <= budget and s.projected <= budget + 0.01
        if s.spent > budget:
            assert s.level == BudgetLevel.EXCEEDED


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def _fixture(env, now=datetime(2026, 12, 11, 0, 0)):
    clock = Clock(now)
    store = InMemoryKeyValueStore()
    meter = EnergyMeter(env.devices, store, clock=clock, max_gap_seconds=10**9)
    switched: list[bool] = []
    service = EnergyBudgetService(meter, store, env.bus, 2.0, switch_to_eco=lambda: switched.append(True), clock=clock)
    return service, meter, clock, store, switched


class TestMeterHistory:
    def test_midnight_closes_day_into_history(self, env):
        _, meter, clock, store, _ = _fixture(env, datetime(2026, 12, 10, 23, 0))
        env.devices.set_attribute("light-salon", "power", True)
        meter.update()
        clock.now += timedelta(hours=1, seconds=1)
        meter.update()
        assert "2026-12-10" in meter.daily_kwh and meter.daily_kwh["2026-12-10"] > 0
        assert meter.month_kwh("2026-12") >= meter.daily_kwh["2026-12-10"]
        meter.persist()
        reloaded = EnergyMeter(env.devices, store, clock=clock)
        assert reloaded.daily_kwh == meter.daily_kwh

    def test_day_change_while_offline_is_recorded(self, env):
        _, meter, clock, store, _ = _fixture(env, datetime(2026, 12, 10, 12, 0))
        meter.today_wh["plug-tv"] = 1500
        meter.persist()
        clock.now = datetime(2026, 12, 12, 9, 0)
        reloaded = EnergyMeter(env.devices, store, clock=clock)
        assert reloaded.daily_kwh["2026-12-10"] == 1.5 and reloaded.today_kwh() == 0


class TestBudgetService:
    def test_disabled_by_default(self, env):
        service, *_ = _fixture(env)
        assert service.status()["current"] is None and service.check() is None

    def test_alert_once_per_level_and_auto_eco(self, env):
        service, meter, _, _, switched = _fixture(env)
        alerts: list[EnergyBudgetAlert] = []
        env.bus.subscribe(EnergyBudgetAlert.TOPIC, alerts.append)
        service.configure(500, auto_eco=True)
        meter.daily_kwh.update({"2026-12-01": 15, "2026-12-05": 15})  # 10 günde 30 kWh = ₺60 → ay ₺186
        assert service.check().level == BudgetLevel.OK and alerts == []

        meter.daily_kwh["2026-12-06"] = 60  # 90 kWh = ₺180 → tahmin ₺558 > ₺500
        assert service.check().level == BudgetLevel.WARNING
        service.check()
        assert [a.level for a in alerts] == ["warning"] and switched == [True]

        meter.daily_kwh["2026-12-07"] = 200  # ₺580 > ₺500
        service.check()
        assert [a.level for a in alerts] == ["warning", "exceeded"]

    def test_settings_persist_and_validate(self, env):
        service, meter, clock, store, _ = _fixture(env)
        service.configure(750, warn_at_percent=90, auto_eco=False)
        again = EnergyBudgetService(meter, store, env.bus, 2.0, clock=clock)
        assert again.status()["monthly_budget"] == 750 and again.warn_at_percent == 90
        with pytest.raises(InvalidValueError):
            service.configure(-5)
        with pytest.raises(InvalidValueError):
            service.configure(100, warn_at_percent=5)
        assert service.configure(None)["current"] is None
