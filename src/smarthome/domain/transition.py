"""Yumuşak geçiş (fade) — bir sayısal özniteliği süre içinde hedefe taşır.

Gerçek akıllı lambalardaki "transition" özelliğinin karşılığıdır. Örnek:
sabah uyandırma ışığı 15 dakikada %1'den %100'e çıkar.

İki eğri desteklenir:

* ``linear`` — değer zamanla doğru orantılı değişir (termostat için doğal).
* ``perceptual`` — insan gözü parlaklığı doğrusal algılamaz (Weber–Fechner);
  düşük seviyelerdeki küçük artışlar büyük görünür. Karesel (ease-in) eğri,
  algılanan parlaklığın düzgün artmasını sağlar. Işıklar için varsayılandır.

``Transition`` değiştirilemez (immutable) bir değer nesnesidir; zamanı
dışarıdan alır, böylece saf ve test edilebilirdir.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

CURVES = ("linear", "perceptual")
MAX_DURATION_SECONDS = 3 * 60 * 60


def ease(progress: float, curve: str) -> float:
    """0..1 ilerlemeyi eğriye göre 0..1 orana çevirir."""
    p = min(max(progress, 0.0), 1.0)
    if curve == "perceptual":
        return p * p
    return p


@dataclass(frozen=True)
class Transition:
    device_id: str
    attribute: str
    start_value: float
    target: float
    started_at: datetime
    duration_seconds: int
    curve: str = "linear"
    as_int: bool = True

    @property
    def ends_at(self) -> datetime:
        return self.started_at + timedelta(seconds=self.duration_seconds)

    def progress(self, now: datetime) -> float:
        if self.duration_seconds <= 0:
            return 1.0
        return min(max((now - self.started_at).total_seconds() / self.duration_seconds, 0.0), 1.0)

    def value_at(self, now: datetime) -> float:
        ratio = ease(self.progress(now), self.curve)
        value = self.start_value + (self.target - self.start_value) * ratio
        return round(value) if self.as_int else round(value, 1)

    def done(self, now: datetime) -> bool:
        return now >= self.ends_at

    def to_dict(self) -> dict:
        data = asdict(self)
        data["started_at"] = self.started_at.isoformat()
        data["ends_at"] = self.ends_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Transition:
        fields = {k: v for k, v in data.items() if k != "ends_at"}
        fields["started_at"] = datetime.fromisoformat(fields["started_at"])
        return cls(**fields)
