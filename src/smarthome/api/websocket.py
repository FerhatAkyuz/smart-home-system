"""Canlı olay akışı — EventBus → WebSocket köprüsü (Observer).

Her bağlı istemci için bir ``asyncio.Queue`` tutulur. EventBus'a joker
abone olan yayıncı, her olayı tüm kuyruklara bırakır. Olay farklı bir
thread'den gelirse ``call_soon_threadsafe`` ile event loop'a aktarılır.
"""

from __future__ import annotations

import asyncio
import json
import logging

from smarthome.application.event_bus import EventBus
from smarthome.application.event_log import jsonable as _jsonable
from smarthome.domain.events import ClockTicked, DomainEvent

logger = logging.getLogger(__name__)


class WebSocketBroadcaster:
    def __init__(self, bus: EventBus, max_queue: int = 500) -> None:
        self._clients: set[asyncio.Queue[str]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._max_queue = max_queue
        bus.subscribe("*", self._on_event)

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def connect(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=self._max_queue)
        self._clients.add(queue)
        return queue

    def disconnect(self, queue: asyncio.Queue[str]) -> None:
        self._clients.discard(queue)

    def _on_event(self, event: DomainEvent) -> None:
        if not self._clients or isinstance(event, ClockTicked):
            return
        message = json.dumps(_jsonable(event.to_dict()), ensure_ascii=False, default=str)
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if self._loop is not None and running is not self._loop:
            self._loop.call_soon_threadsafe(self._fan_out, message)
        else:
            self._fan_out(message)

    def _fan_out(self, message: str) -> None:
        for queue in list(self._clients):
            if queue.full():  # yavaş istemci: en eski mesajı at
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:  # pragma: no cover
                    pass
            queue.put_nowait(message)
