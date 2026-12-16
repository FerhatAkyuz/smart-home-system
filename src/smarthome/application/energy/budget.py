"""Enerji bütçesi servisi — aşım öncesi uyarı ve isteğe bağlı otomatik tasarruf.

* Bütçe ayarları ``KeyValueStore``'da kalıcıdır.
* ``check()`` kalp atışından dakikada bir çağrılır. Seviye **yükseldiğinde**
  ``EnergyBudgetAlert`` olayı yayınlanır; aynı ay içinde aynı seviye için
  ikinci kez uyarılmaz (bildirim yağmuru olmaz). Yeni ayda sayaç sıfırlanır.
* ``auto_eco`` açıksa uyarı seviyesine ulaşıldığında enerji modu otomatik
  olarak ``eco`` stratejisine geçirilir (Strategy deseniyle doğal birleşim).
"""

from __future__ import annotations

import calendar
from collections.abc import Callable
from datetime import datetime

from smarthome.application.energy.meter import EnergyMeter
from smarthome.application.event_bus import EventBus
from smarthome.application.ports import KeyValueStore
from smarthome.domain.budget import BudgetLevel, BudgetStatus, evaluate_budget
from smarthome.domain.events import EnergyBudgetAlert
from smarthome.domain.exceptions import InvalidValueError


class EnergyBudgetService:
    NAMESPACE, KEY = "energy", "budget"

    def __init__(
        self,
        meter: EnergyMeter,
        store: KeyValueStore,
        bus: EventBus,
        tariff_per_kwh: float,
        switch_to_eco: Callable[[], object] = lambda: None,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._meter, self._store, self._bus, self._clock = meter, store, bus, clock
        self._tariff = tariff_per_kwh
        self._switch_to_eco = switch_to_eco
        saved = store.get(self.NAMESPACE, self.KEY) or {}
        self.monthly_budget: float | None = saved.get("monthly_budget")
        self.warn_at_percent: float = saved.get("warn_at_percent", 80.0)
        self.auto_eco: bool = saved.get("auto_eco", False)
        self._alerted: dict[str, int] = saved.get("alerted", {})  # ay → bildirilen en yüksek seviye

    def configure(
        self, monthly_budget: float | None, warn_at_percent: float | None = None, auto_eco: bool | None = None
    ) -> dict:
        if monthly_budget is not None and monthly_budget <= 0:
            raise InvalidValueError("Aylık bütçe pozitif olmalı (kapatmak için null gönderin)")
        if warn_at_percent is not None and not 10 <= warn_at_percent <= 100:
            raise InvalidValueError("Uyarı eşiği %10-%100 arası olmalı")
        self.monthly_budget = monthly_budget
        if warn_at_percent is not None:
            self.warn_at_percent = warn_at_percent
        if auto_eco is not None:
            self.auto_eco = auto_eco
        self._alerted.pop(self._month(), None)  # yeni ayarla bu ay yeniden değerlendir
        self._save()
        return self.status()

    def evaluate(self) -> BudgetStatus | None:
        if not self.monthly_budget:
            return None
        now = self._clock()
        days_in_month = calendar.monthrange(now.year, now.month)[1]
        elapsed = (now.day - 1) + (now.hour * 3600 + now.minute * 60 + now.second) / 86400
        return evaluate_budget(
            self._month(),
            self.monthly_budget,
            self._tariff,
            self._meter.month_kwh(self._month()),
            elapsed,
            days_in_month,
            self.warn_at_percent,
        )

    def status(self) -> dict:
        result = self.evaluate()
        return {
            "monthly_budget": self.monthly_budget,
            "warn_at_percent": self.warn_at_percent,
            "auto_eco": self.auto_eco,
            "tariff_per_kwh": self._tariff,
            "current": result.to_dict() if result else None,
        }

    def check(self) -> BudgetStatus | None:
        result = self.evaluate()
        if result is None or result.level == BudgetLevel.OK:
            return result
        already = self._alerted.get(result.month, 0)
        if result.level.rank <= already:
            return result
        self._alerted = {result.month: result.level.rank}  # eski ayları unut
        self._save()
        eco = self.auto_eco
        self._bus.publish(
            EnergyBudgetAlert(
                level=result.level.value,
                month=result.month,
                spent=result.spent,
                budget=result.budget,
                projected=result.projected,
                switched_to_eco=eco,
            )
        )
        if eco:
            self._switch_to_eco()
        return result

    def _month(self) -> str:
        return self._clock().strftime("%Y-%m")

    def _save(self) -> None:
        self._store.put(
            self.NAMESPACE,
            self.KEY,
            {
                "monthly_budget": self.monthly_budget,
                "warn_at_percent": self.warn_at_percent,
                "auto_eco": self.auto_eco,
                "alerted": self._alerted,
            },
        )
