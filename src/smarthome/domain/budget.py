"""Aylık enerji bütçesi — saf hesaplama (Value Object).

Girdi: aylık bütçe (₺), tarife (₺/kWh), ay başından bugüne kWh, ayın kaçıncı
günü olduğumuz ve günün ne kadarının geçtiği. Çıktı: harcanan, ay sonu
tahmini, kalan günler için günlük izin ve seviye.

Ay sonu tahmini, **geçen süreye göre ortalama** ile yapılır:

    tahmin = harcanan / geçen_gün × ayın_gün_sayısı

Ayın ilk saatlerinde (geçen süre < 6 saat) tahmin çok oynak olduğundan
seviye yalnızca gerçekleşen harcamaya göre belirlenir.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum

MIN_ELAPSED_DAYS_FOR_PROJECTION = 0.25


class BudgetLevel(str, Enum):
    OK = "ok"
    WARNING = "warning"  # tahmin bütçeyi aşacak ya da uyarı eşiği geçildi
    EXCEEDED = "exceeded"  # gerçekleşen harcama bütçeyi aştı

    @property
    def rank(self) -> int:
        return {"ok": 0, "warning": 1, "exceeded": 2}[self.value]


@dataclass(frozen=True)
class BudgetStatus:
    month: str
    budget: float
    spent: float
    month_kwh: float
    projected: float | None
    percent: float
    level: BudgetLevel
    daily_allowance: float | None  # kalan günler için günlük harcama sınırı

    def to_dict(self) -> dict:
        data = asdict(self)
        data["level"] = self.level.value
        return data


def evaluate_budget(
    month: str,
    budget: float,
    tariff_per_kwh: float,
    month_kwh: float,
    elapsed_days: float,
    days_in_month: int,
    warn_at_percent: float = 80.0,
) -> BudgetStatus:
    if budget <= 0:
        raise ValueError("Bütçe pozitif olmalı")
    if not 0 <= elapsed_days <= days_in_month:
        raise ValueError("Geçen gün 0 ile ayın gün sayısı arasında olmalı")
    spent = round(month_kwh * tariff_per_kwh, 2)
    projected = (
        round(spent / elapsed_days * days_in_month, 2) if elapsed_days >= MIN_ELAPSED_DAYS_FOR_PROJECTION else None
    )
    percent = round(spent / budget * 100, 1)
    if spent > budget:
        level = BudgetLevel.EXCEEDED
    elif percent >= warn_at_percent or (projected is not None and projected > budget):
        level = BudgetLevel.WARNING
    else:
        level = BudgetLevel.OK
    remaining_days = days_in_month - elapsed_days
    allowance = round(max(budget - spent, 0) / remaining_days, 2) if remaining_days > 0 else None
    return BudgetStatus(month, budget, spent, round(month_kwh, 3), projected, percent, level, allowance)
