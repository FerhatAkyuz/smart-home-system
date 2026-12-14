"""Gün doğumu / gün batımı hesabı (saf domain mantığı, yalnızca ``math``).

"Akşam ışıkları aç" kuralı sabit saatle (ör. 18:00) yazıldığında mevsimle
kayar: İstanbul'da Haziran'da gün 20:39'da, Aralık'ta 17:36'da batar.
Bu modül, Wikipedia'daki *Sunrise equation* (NOAA basitleştirmesi)
algoritmasıyla verilen tarih ve konum için gün doğumu/batımını ±2 dk
doğrulukla hesaplar. İnternet veya harici servis gerektirmez.

Adımlar: Julian gün → ortalama güneş anomalisi (M) → merkez denklemi (C)
→ ekliptik boylam (λ) → güneş geçişi → deklinasyon (δ) → saat açısı (ω₀).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

J2000 = 2451545.0
_EPOCH = datetime(2000, 1, 1, 12, tzinfo=UTC)  # JD 2451545.0
SUN_ALTITUDE = -0.833  # derece: kırılma + güneş diskinin yarıçapı
AXIAL_TILT = 23.4397


@dataclass(frozen=True)
class SunTimes:
    sunrise: datetime | None  # kutup gecesi/gündüzünde None
    sunset: datetime | None
    polar: str | None = None  # "day" | "night" | None

    def is_dark(self, moment: datetime) -> bool:
        if self.polar is not None:
            return self.polar == "night"
        if self.sunrise is None or self.sunset is None:  # pragma: no cover - polar dışında olamaz
            return False
        return not (self.sunrise <= moment < self.sunset)


def _sin(deg: float) -> float:
    return math.sin(math.radians(deg))


def _cos(deg: float) -> float:
    return math.cos(math.radians(deg))


def _julian_to_utc(jd: float) -> datetime:
    return _EPOCH + timedelta(days=jd - J2000)


def sun_times_utc(day: date, latitude: float, longitude: float) -> SunTimes:
    """Verilen günün gün doğumu/batımı (UTC, tz bilgili)."""
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Geçersiz koordinat")
    jd = day.toordinal() + 1721424.5  # o günün 00:00 UTC'sinin Julian günü
    n = math.ceil(jd - J2000 + 0.0008)
    mean_solar_noon = n - longitude / 360
    m = (357.5291 + 0.98560028 * mean_solar_noon) % 360
    c = 1.9148 * _sin(m) + 0.0200 * _sin(2 * m) + 0.0003 * _sin(3 * m)
    lam = (m + c + 180 + 102.9372) % 360
    transit = J2000 + mean_solar_noon + 0.0053 * _sin(m) - 0.0069 * _sin(2 * lam)
    sin_decl = _sin(lam) * _sin(AXIAL_TILT)
    cos_decl = math.cos(math.asin(sin_decl))
    cos_omega = (_sin(SUN_ALTITUDE) - _sin(latitude) * sin_decl) / (_cos(latitude) * cos_decl)
    if cos_omega < -1:
        return SunTimes(None, None, polar="day")
    if cos_omega > 1:
        return SunTimes(None, None, polar="night")
    omega = math.degrees(math.acos(cos_omega))
    return SunTimes(_julian_to_utc(transit - omega / 360), _julian_to_utc(transit + omega / 360))


def sun_times_local(day: date, latitude: float, longitude: float, utc_offset: timedelta) -> SunTimes:
    """Uygulamanın saatiyle karşılaştırılabilir *naive* yerel saatler."""
    utc = sun_times_utc(day, latitude, longitude)
    if utc.polar is not None:
        return utc

    def local(t: datetime | None) -> datetime | None:
        return None if t is None else (t + utc_offset).replace(tzinfo=None)

    return SunTimes(local(utc.sunrise), local(utc.sunset))
