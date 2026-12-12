"""Son olayların tutulduğu halka arabellek (event history)."""

from __future__ import annotations

from collections import deque

from smarthome.application.event_bus import EventBus
from smarthome.domain.events import ClockTicked, DomainEvent


class EventLog:
    def __init__(self, bus: EventBus, capacity: int = 500) -> None:
        self._events: deque[DomainEvent] = deque(maxlen=capacity)
        bus.subscribe("*", self._record)

    def _record(self, event: DomainEvent) -> None:
        if isinstance(event, ClockTicked):
            return  # gürültü
        self._events.append(event)

    def recent(self, limit: int = 50, topic_prefix: str | None = None) -> list[dict]:
        items = [e for e in reversed(self._events) if topic_prefix is None or e.topic.startswith(topic_prefix)]
        return [_jsonable(e.to_dict()) for e in items[:limit]]

    def __len__(self) -> int:
        return len(self._events)


def _jsonable(data: dict) -> dict:
    out = {}
    for k, v in data.items():
        out[k] = v if isinstance(v, (str, int, float, bool, type(None), list, dict)) else str(v)
    return out
