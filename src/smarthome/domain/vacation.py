"""Tatil modu — "evde biri var" izlenimi veren ışık planı.

Işıkları her akşam aynı saatte yakıp söndürmek dışarıdan kolayca fark
edilir. Bu modül her akşam için **farklı ama tekrar üretilebilir** bir plan
çıkarır: tohum ``(tarih, cihaz)`` olduğu için aynı gün aynı plan üretilir
(test edilebilir, yeniden başlatmada plan değişmez), ertesi gün değişir.

Saf fonksiyondur: saat, rastgelelik ve cihaz deposundan bağımsızdır.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

MINUTES_PER_DAY = 24 * 60


@dataclass(frozen=True)
class Interval:
    """[start, end) dakika aralığı (gün başından itibaren)."""

    start: int
    end: int

    def contains(self, minute: int) -> bool:
        return self.start <= minute < self.end

    def to_dict(self) -> dict:
        return {"on": _fmt(self.start), "off": _fmt(self.end)}


def _fmt(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def parse_hhmm(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def _rng(day: str, device_id: str) -> random.Random:
    digest = hashlib.sha256(f"{day}|{device_id}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))  # noqa: S311 — kriptografik değil


def plan_evening(
    day: str,
    device_ids: list[str],
    window_start: int,
    window_end: int,
    min_minutes: int = 20,
    max_minutes: int = 90,
) -> dict[str, list[Interval]]:
    """Her ışık için pencere içinde 1-2 çakışmasız yanma aralığı üretir.

    Pencerenin en az bir bölümünde en az bir ışığın yanık olması garanti
    edilir (aksi halde ev tamamen karanlık kalıp boş olduğunu ele verir).
    """
    if not 0 <= window_start < window_end <= MINUTES_PER_DAY:
        raise ValueError("Pencere 00:00-24:00 içinde ve başlangıç < bitiş olmalı")
    span = window_end - window_start
    max_minutes = min(max_minutes, span)
    min_minutes = min(min_minutes, max_minutes)
    plan: dict[str, list[Interval]] = {}
    for device_id in sorted(device_ids):
        rng = _rng(day, device_id)
        intervals: list[Interval] = []
        cursor = window_start
        for _ in range(rng.randint(1, 2)):
            length = rng.randint(min_minutes, max_minutes)
            latest_start = window_end - length
            if latest_start < cursor:
                break
            start = rng.randint(cursor, latest_start)
            intervals.append(Interval(start, start + length))
            cursor = start + length + 10  # iki yanma arasında en az 10 dk karanlık
        plan[device_id] = intervals
    if device_ids and not any(plan.values()):
        first = sorted(device_ids)[0]
        plan[first] = [Interval(window_start, window_start + max(min_minutes, 1))]
    return plan


def desired_on(plan: dict[str, list[Interval]], minute: int) -> set[str]:
    """Verilen dakikada yanık olması gereken ışıklar."""
    return {d for d, intervals in plan.items() if any(i.contains(minute) for i in intervals)}
