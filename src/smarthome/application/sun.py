"""Güneş servisi — konuma göre gün doğumu/batımı ve "hava karanlık mı?".

Domain'deki saf hesabı (``domain/solar.py``) uygulamanın saati ve
yapılandırılmış konumla birleştirir; sonuçları gün başına önbelleğe alır.
Scheduler bu servisi kullanarak her dakikalık ``ClockTicked`` olayına
"gün doğumuna/batımına kaç dakika var" bilgisini ekler; böylece
``{"sun": "sunset", "offset_minutes": -30}`` tetikleyicisi saf ve test
edilebilir kalır (konum bilgisine ihtiyaç duymaz).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta

from smarthome.domain.solar import SunTimes, sun_times_local


class SunService:
    def __init__(
        self,
        latitude: float,
        longitude: float,
        utc_offset: timedelta | None = None,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.latitude = latitude
        self.longitude = longitude
        # Verilmezse uygulamanın saatiyle aynı (sistemin yerel) saat dilimi
        self.utc_offset = (
            utc_offset if utc_offset is not None else (datetime.now().astimezone().utcoffset() or timedelta())
        )
        self._clock = clock
        self._cache: dict[date, SunTimes] = {}

    def times(self, day: date | None = None) -> SunTimes:
        day = day or self._clock().date()
        if day not in self._cache:
            self._cache = {day: sun_times_local(day, self.latitude, self.longitude, self.utc_offset)}
        return self._cache[day]

    def is_dark(self, moment: datetime | None = None) -> bool:
        moment = moment or self._clock()
        return self.times(moment.date()).is_dark(moment)

    def minutes_from(self, moment: datetime) -> dict[str, int | None]:
        """Dakika hassasiyetinde gün doğumu/batımına göre konum (negatif = önce)."""
        t = self.times(moment.date())
        minute = moment.replace(second=0, microsecond=0)

        def diff(target: datetime | None) -> int | None:
            if target is None:
                return None
            return round((minute - target.replace(second=0, microsecond=0)).total_seconds() / 60)

        return {"sunrise": diff(t.sunrise), "sunset": diff(t.sunset)}

    def status(self) -> dict:
        t = self.times()
        fmt = lambda d: d.strftime("%H:%M") if d else None  # noqa: E731
        return {
            "date": self._clock().date().isoformat(),
            "sunrise": fmt(t.sunrise),
            "sunset": fmt(t.sunset),
            "polar": t.polar,
            "is_dark": self.is_dark(),
            "latitude": self.latitude,
            "longitude": self.longitude,
        }
