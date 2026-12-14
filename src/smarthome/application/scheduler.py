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

**Kalıcılık (v1.2):** Bir fonksiyon nesnesi diske yazılamaz. Bu yüzden
kalıcı işler *veri* olarak kurulur: ``schedule_task(key, delay, kind, payload)``.
``kind`` önceden ``register_handler`` ile kaydedilmiş bir işleyiciye eşlenir
(Command deseninin serileştirilebilir biçimi). İşler ``KeyValueStore``'a
yazılır; yeniden başlatmada ``restore()`` onları geri yükler. Kapalıyken
vadesi geçmiş işler ilk tick'te çalışır; ``max_lateness_seconds``'tan daha
geç kalmış olanlar (ör. dünkü sabah rutini) çalıştırılmadan atılır.
"""

from __future__ import annotations

import functools
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from smarthome.application.event_bus import EventBus
from smarthome.application.ports import KeyValueStore
from smarthome.application.sun import SunService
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
    kind: str | None = None  # kalıcı işlerde işleyici adı
    payload: dict[str, Any] | None = None

    @property
    def persistent(self) -> bool:
        return self.kind is not None

    def to_record(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "due_at": self.due_at.isoformat(),
            "description": self.description,
            "kind": self.kind,
            "payload": self.payload,
        }


class Scheduler:
    NAMESPACE = "timers"

    def __init__(
        self,
        bus: EventBus,
        clock: Callable[[], datetime] = datetime.now,
        store: KeyValueStore | None = None,
        max_lateness_seconds: float = 6 * 3600,
        sun: SunService | None = None,
    ) -> None:
        self._sun = sun
        self._bus = bus
        self._clock = clock
        self._store = store
        self.max_lateness_seconds = max_lateness_seconds
        self._handlers: dict[str, Callable[[dict[str, Any]], object]] = {}
        self.dropped = 0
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
        self._add(job)
        return job

    # ----------------------------------------------------------- kalıcı işler
    def register_handler(self, kind: str, handler: Callable[[dict[str, Any]], object]) -> None:
        self._handlers[kind] = handler

    def schedule_task(
        self, key: str, delay_seconds: float, kind: str, payload: dict[str, Any], description: str = ""
    ) -> ScheduledJob:
        """Serileştirilebilir (veri olarak tanımlı) iş: yeniden başlatmada kaybolmaz."""
        if kind not in self._handlers:
            raise InvalidValueError(f"Kayıtlı olmayan iş türü: {kind}")
        if not 0 <= delay_seconds <= MAX_DELAY_SECONDS:
            raise InvalidValueError(f"Gecikme 0-{MAX_DELAY_SECONDS} sn arasında olmalı")
        job = self._job_from(key, self._clock() + timedelta(seconds=delay_seconds), kind, payload, description)
        self._add(job)
        return job

    def _job_from(self, key: str, due_at: datetime, kind: str, payload: dict, description: str) -> ScheduledJob:
        handler = self._handlers[kind]
        return ScheduledJob(key, due_at, functools.partial(handler, payload), description, kind, payload)

    def restore(self) -> int:
        """Depodaki kalıcı işleri geri yükler; yüklenen iş sayısını döndürür."""
        if self._store is None:
            return 0
        loaded = 0
        for key, rec in self._store.all(self.NAMESPACE).items():
            if rec.get("kind") not in self._handlers:
                logger.warning("Bilinmeyen türde kalıcı iş atlandı: %s", key)
                self._store.remove(self.NAMESPACE, key)
                continue
            job = self._job_from(
                key,
                datetime.fromisoformat(rec["due_at"]),
                rec["kind"],
                rec.get("payload") or {},
                rec.get("description", ""),
            )
            with self._lock:
                self._jobs[key] = job
            loaded += 1
        return loaded

    def _add(self, job: ScheduledJob) -> None:
        with self._lock:
            old = self._jobs.get(job.key)
            self._jobs[job.key] = job  # aynı anahtar → süre sıfırlanır
        if job.persistent and self._store is not None:
            self._store.put(self.NAMESPACE, job.key, job.to_record())
        elif old is not None and old.persistent and self._store is not None:
            self._store.remove(self.NAMESPACE, job.key)

    def _forget(self, job: ScheduledJob) -> None:
        if job.persistent and self._store is not None:
            self._store.remove(self.NAMESPACE, job.key)

    def cancel(self, key: str) -> bool:
        with self._lock:
            job = self._jobs.pop(key, None)
        if job is not None:
            self._forget(job)
        return job is not None

    def cancel_prefix(self, prefix: str) -> int:
        with self._lock:
            jobs = [self._jobs.pop(k) for k in [k for k in self._jobs if k.startswith(prefix)]]
        for job in jobs:
            self._forget(job)
        return len(jobs)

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
                "persistent": j.persistent,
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
            self._forget(job)
            lateness = (now - job.due_at).total_seconds()
            if lateness > self.max_lateness_seconds:
                self.dropped += 1
                logger.warning("Çok gecikmiş iş atlandı (%s, %.0f sn geç)", job.key, lateness)
                continue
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
            offsets = self._sun.minutes_from(now) if self._sun else {"sunrise": None, "sunset": None}
            self._bus.publish(
                ClockTicked(
                    hhmm=hhmm,
                    weekday=now.weekday(),
                    date=now.date().isoformat(),
                    minutes_from_sunrise=offsets["sunrise"],
                    minutes_from_sunset=offsets["sunset"],
                )
            )
