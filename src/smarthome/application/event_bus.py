"""Olay veri yolu — Observer / Publish-Subscribe deseni.

* Aboneler bir *topic* (``"device.state_changed"``) veya joker ``"*"`` ile
  kaydolur.
* Yayınlama **kuyruk tabanlıdır**: bir işleyici yeni olay yayınlarsa (ör.
  otomasyon kuralı bir lambayı açar), bu olay mevcut dağıtım bittikten sonra
  işlenir. Böylece derin özyineleme ve sıra karışıklığı önlenir.
* Bir abonenin hatası diğer aboneleri etkilemez (hata izolasyonu).
* Sonsuz döngülere karşı tek bir yayın zincirinde en fazla
  ``max_cascade`` olay işlenir.

EventBus aynı zamanda bileşenler arasında bir **Mediator** görevi görür:
güvenlik sistemi, otomasyon motoru, bildirim servisi ve WebSocket yayıncısı
birbirini tanımadan iş birliği yapar.
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict, deque
from typing import Callable, Iterable

from smarthome.domain.events import DomainEvent

logger = logging.getLogger(__name__)

EventHandler = Callable[[DomainEvent], None]
WILDCARD = "*"


class EventBus:
    def __init__(self, max_cascade: int = 500) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)
        self._queue: deque[DomainEvent] = deque()
        self._dispatching = False
        self._lock = threading.RLock()
        self.max_cascade = max_cascade
        self.errors: list[tuple[DomainEvent, Exception]] = []
        self.published_count = 0

    def subscribe(self, topic: str, handler: EventHandler) -> Callable[[], None]:
        """Abone ekler ve aboneliği iptal eden bir fonksiyon döndürür."""
        with self._lock:
            self._subscribers[topic].append(handler)

        def unsubscribe() -> None:
            self.unsubscribe(topic, handler)

        return unsubscribe

    def unsubscribe(self, topic: str, handler: EventHandler) -> None:
        with self._lock:
            if handler in self._subscribers.get(topic, []):
                self._subscribers[topic].remove(handler)

    def subscriber_count(self, topic: str | None = None) -> int:
        if topic is None:
            return sum(len(v) for v in self._subscribers.values())
        return len(self._subscribers.get(topic, []))

    def publish(self, event: DomainEvent) -> None:
        with self._lock:
            self._queue.append(event)
            if self._dispatching:
                return
            self._dispatching = True
            try:
                processed = 0
                while self._queue:
                    current = self._queue.popleft()
                    processed += 1
                    if processed > self.max_cascade:
                        logger.error("Olay kaskad sınırı aşıldı; kuyruk temizleniyor (olası döngü)")
                        self._queue.clear()
                        break
                    self._dispatch(current)
            finally:
                self._dispatching = False

    def publish_all(self, events: Iterable[DomainEvent]) -> None:
        for e in events:
            self.publish(e)

    def _dispatch(self, event: DomainEvent) -> None:
        self.published_count += 1
        handlers = list(self._subscribers.get(event.topic, [])) + list(self._subscribers.get(WILDCARD, []))
        for handler in handlers:
            try:
                handler(event)
            except Exception as exc:  # noqa: BLE001 - abone hataları izole edilir
                logger.exception("Olay işleyici hatası (%s): %s", event.topic, exc)
                self.errors.append((event, exc))
