"""Zamanlayıcı servisi — gecikmeli işler ve uygulama saati.

İki sorumluluğu vardır:

1. **Gecikmeli işler:** ``schedule(key, delay, fn)`` bir işi ileri bir zamana
   kurar. Aynı anahtarla tekrar kurmak önceki işi iptal edip süreyi
   **sıfırlar** (restart semantiği). Örnek: "hareket bitince 2 dk sonra
   ışığı kapat" kuralında her yeni hareket kapatma zamanlayıcısını yeniler.
2. **Uygulama saati:** Dakika değiştiğinde ``ClockTicked`` yayınlar. v1.0'da
   bu olay simülatörden geliyordu; simülasyon kapalıyken zaman tetikli
   kurallar çalışmıyordu. Artık saat, uygulamanın kendi kalp atışıdır.

``tick()`` API sürecindeki kalp atışı tarafından saniyede bir çağrılır;
saat enjekte edildiği için testler gerçek zamanı beklemez.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from smarthome.application.event_bus import EventBus
from smarthome.domain.events import ClockTicked
from smarthome.domain.exceptions import InvalidValueError

logger = logging.getLogger(__name__)

MAX_DELAY_SECONDS = 24 * 3600


@dataclass
class ScheduledJob:
    key: str
    due_at: datetime
    callback: Callable[[], object] = field(repr=False)
    description: str = ""


class Scheduler:
    def __init__(self, bus: EventBus, clock: Callable[[], datetime] = datetime.now) -> None:
        self._bus = bus
        self._clock = clock
        self._jobs: dict[str, ScheduledJob] = {}
        self._lock = threading.RLock()
        self._last_minute: str | None = None
        self.executed = 0
        self.failures = 0

    def schedule(
        self, key: str, delay_seconds: float, callback: Callable[[], object], description: str = ""
    ) -> ScheduledJob:
        if not 0 <= delay_seconds <= MAX_DELAY_SECONDS:
            raise InvalidValueError(f"Gecikme 0-{MAX_DELAY_SECONDS} sn arasında olmalı")
        job = ScheduledJob(key, self._clock() + timedelta(seconds=delay_seconds), callback, description)
        with self._lock:
            self._jobs[key] = job  # aynı anahtar → süre sıfırlanır
        return job

    def cancel(self, key: str) -> bool:
        with self._lock:
            return self._jobs.pop(key, None) is not None

    def cancel_prefix(self, prefix: str) -> int:
        with self._lock:
            keys = [k for k in self._jobs if k.startswith(prefix)]
            for k in keys:
                del self._jobs[k]
            return len(keys)

    def pending(self) -> list[dict]:
        now = self._clock()
        with self._lock:
            jobs = sorted(self._jobs.values(), key=lambda j: j.due_at)
        return [
            {
                "key": j.key,
                "description": j.description,
                "due_at": j.due_at.isoformat(timespec="seconds"),
                "seconds_remaining": max(0, int((j.due_at - now).total_seconds() + 0.999)),
            }
            for j in jobs
        ]

    def tick(self) -> int:
        """Vadesi gelen işleri çalıştırır; çalışan iş sayısını döndürür."""
        now = self._clock()
        self._emit_clock(now)
        with self._lock:
            due = [j for j in self._jobs.values() if j.due_at <= now]
            for job in due:
                del self._jobs[job.key]
        for job in sorted(due, key=lambda j: j.due_at):
            try:
                job.callback()
                self.executed += 1
            except Exception as exc:
                self.failures += 1
                logger.warning("Zamanlanmış iş başarısız (%s): %s", job.key, exc)
        return len(due)

    def _emit_clock(self, now: datetime) -> None:
        hhmm = now.strftime("%H:%M")
        if hhmm != self._last_minute:
            self._last_minute = hhmm
            self._bus.publish(ClockTicked(hhmm=hhmm, weekday=now.weekday()))
