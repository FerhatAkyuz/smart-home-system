"""Enerji sayacı — gücün zaman üzerinden entegrali (kWh).

v1.0 raporu "anlık güç × 24 saat" ile günlük tüketim *tahmin* ediyordu:
termostat o an ısıtıyorsa günlük maliyet uçuyor, beklemedeyse sıfıra
yakın çıkıyordu. Gerçek bir elektrik sayacı gibi bu sınıf her adımda
cihazların gücünü geçen süreyle çarpıp biriktirir:

    E += P(t_önceki) · (t_şimdi − t_önceki)

* Cihaz bazında **bugün** ve **toplam** Wh tutulur; gün değişince günlük
  sayaç sıfırlanır ve biten günün toplamı ``daily_kwh`` geçmişine yazılır
  (aylık bütçe hesabı için; son ``HISTORY_DAYS`` gün saklanır).
* Durum ``KeyValueStore``'a periyodik olarak yazılır; SQLite kullanılırken
  yeniden başlatmada sayaç kaldığı yerden devam eder.
* Kalp atışı uzun süre durursa (ör. bilgisayar uykuya geçti) boşluk
  ``max_gap_seconds`` ile sınırlanır; sahte tüketim üretilmez.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import datetime

from smarthome.application.devices import DeviceService
from smarthome.application.ports import KeyValueStore


class EnergyMeter:
    NAMESPACE, KEY = "energy", "meter"
    HISTORY_DAYS = 400

    def __init__(
        self,
        devices: DeviceService,
        store: KeyValueStore,
        clock: Callable[[], datetime] = datetime.now,
        max_gap_seconds: float = 30.0,
        persist_every_seconds: float = 30.0,
    ) -> None:
        self._devices = devices
        self._store = store
        self._clock = clock
        self.max_gap_seconds = max_gap_seconds
        self.persist_every_seconds = persist_every_seconds
        self.today_wh: dict[str, float] = defaultdict(float)
        self.total_wh: dict[str, float] = defaultdict(float)
        self.daily_kwh: dict[str, float] = {}  # "YYYY-MM-DD" → biten günlerin tüketimi
        self._last_power: dict[str, float] = {}
        self._last_time: datetime | None = None
        self._last_persist: datetime | None = None
        self.day = self._clock().date().isoformat()
        self.started_at = self._clock()
        self._load()

    # ------------------------------------------------------------ ölçüm
    def update(self) -> None:
        now = self._clock()
        if self._last_time is not None:
            dt = min((now - self._last_time).total_seconds(), self.max_gap_seconds)
            if dt > 0:
                today = now.date().isoformat()
                if today != self.day:  # gece yarısı: aralığı ikiye böl
                    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
                    before = min(max((midnight - self._last_time).total_seconds(), 0.0), dt)
                    self._accumulate(before)
                    self._close_day()
                    self.day = today
                    dt -= before
                self._accumulate(dt)
        self._last_power = {d.id: d.power_consumption_watts() for d in self._devices.list()}
        self._last_time = now
        if self._last_persist is None or (now - self._last_persist).total_seconds() >= self.persist_every_seconds:
            self.persist()

    def _accumulate(self, seconds: float) -> None:
        for device_id, watts in self._last_power.items():
            wh = watts * seconds / 3600
            self.today_wh[device_id] += wh
            self.total_wh[device_id] += wh

    def _close_day(self) -> None:
        self.daily_kwh[self.day] = round(self.today_kwh(), 4)
        for old in sorted(self.daily_kwh)[: -self.HISTORY_DAYS]:
            del self.daily_kwh[old]
        self.today_wh.clear()

    # ------------------------------------------------------------ sorgu
    def month_kwh(self, month: str | None = None) -> float:
        """Ay başından bugüne (bugün dahil) ölçülen tüketim. ``month`` = "YYYY-MM"."""
        month = month or self.day[:7]
        past = sum(v for d, v in self.daily_kwh.items() if d.startswith(month) and d != self.day)
        return past + (self.today_kwh() if self.day.startswith(month) else 0.0)

    def today_kwh(self) -> float:
        return sum(self.today_wh.values()) / 1000

    def total_kwh(self) -> float:
        return sum(self.total_wh.values()) / 1000

    def device_kwh(self, top: int | None = None) -> list[dict]:
        names = {d.id: d.name for d in self._devices.list()}
        items = sorted(self.today_wh.items(), key=lambda kv: -kv[1])
        rows = [
            {
                "id": k,
                "name": names.get(k, k),
                "today_kwh": round(v / 1000, 4),
                "total_kwh": round(self.total_wh[k] / 1000, 4),
            }
            for k, v in items
        ]
        return rows[:top] if top else rows

    def projected_daily_kwh(self) -> float | None:
        """Bugünkü ölçüm hızıyla gün sonu tahmini (en az 1 dk veri gerekir)."""
        now = self._clock()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        since = max(midnight, self.started_at)
        hours = (now - since).total_seconds() / 3600
        if hours < 1 / 60:
            return None
        avg_kw = self.today_kwh() / hours
        return self.today_kwh() + avg_kw * (24 - now.hour - now.minute / 60)

    # ------------------------------------------------------------ kalıcılık
    def persist(self) -> None:
        self._store.put(
            self.NAMESPACE,
            self.KEY,
            {
                "day": self.day,
                "today_wh": dict(self.today_wh),
                "total_wh": dict(self.total_wh),
                "daily_kwh": dict(self.daily_kwh),
            },
        )
        self._last_persist = self._clock()

    def _load(self) -> None:
        data = self._store.get(self.NAMESPACE, self.KEY)
        if not data:
            return
        self.total_wh.update(data.get("total_wh", {}))
        self.daily_kwh.update(data.get("daily_kwh", {}))
        if data.get("day") == self.day:
            self.today_wh.update(data.get("today_wh", {}))
        elif data.get("day"):  # kapalıyken gün değişti → kayıtlı günü geçmişe yaz
            saved_kwh = sum(data.get("today_wh", {}).values()) / 1000
            self.daily_kwh.setdefault(data["day"], round(saved_kwh, 4))

    def reset(self) -> None:
        self.today_wh.clear()
        self.total_wh.clear()
        self.persist()
