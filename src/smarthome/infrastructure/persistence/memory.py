"""Bellek içi repository uygulamaları — testler ve hızlı demo için."""

from __future__ import annotations

import copy
import threading
from collections import deque
from datetime import UTC, datetime
from typing import Generic, TypeVar

from smarthome.application.ports import (
    DeviceRepository,
    EventStore,
    KeyValueStore,
    RoomRepository,
    UserRepository,
)
from smarthome.domain.devices.base import Device
from smarthome.domain.home import Room
from smarthome.domain.users import User

T = TypeVar("T")


class _InMemoryMixin(Generic[T]):
    def __init__(self) -> None:
        self._items: dict[str, T] = {}
        self._lock = threading.RLock()

    def _key(self, entity: T) -> str:
        return entity.id  # type: ignore[attr-defined]

    def get(self, entity_id: str) -> T | None:
        return self._items.get(entity_id)

    def list(self) -> list[T]:
        with self._lock:
            return list(self._items.values())

    def save(self, entity: T) -> None:
        with self._lock:
            self._items[self._key(entity)] = entity

    def delete(self, entity_id: str) -> bool:
        with self._lock:
            return self._items.pop(entity_id, None) is not None


class InMemoryDeviceRepository(_InMemoryMixin[Device], DeviceRepository):
    pass


class InMemoryRoomRepository(_InMemoryMixin[Room], RoomRepository):
    pass


class InMemoryUserRepository(_InMemoryMixin[User], UserRepository):
    pass


class InMemoryKeyValueStore(KeyValueStore):
    def __init__(self) -> None:
        self._data: dict[str, dict[str, dict]] = {}

    def put(self, namespace: str, key: str, value: dict) -> None:
        self._data.setdefault(namespace, {})[key] = copy.deepcopy(value)

    def get(self, namespace: str, key: str) -> dict | None:
        value = self._data.get(namespace, {}).get(key)
        return copy.deepcopy(value) if value is not None else None

    def all(self, namespace: str) -> dict[str, dict]:
        return copy.deepcopy(self._data.get(namespace, {}))

    def remove(self, namespace: str, key: str) -> bool:
        return self._data.get(namespace, {}).pop(key, None) is not None


class InMemoryEventStore(EventStore):
    """Sınırlı kapasiteli halka arabellek."""

    def __init__(self, capacity: int = 2000) -> None:
        self._events: deque[dict] = deque(maxlen=capacity)

    def append(self, event: dict) -> None:
        self._events.append(event)

    def _matching(self, topic_prefix=None, device_id=None, since=None):
        since_iso = _iso(since)
        for e in reversed(self._events):
            if topic_prefix and not e["topic"].startswith(topic_prefix):
                continue
            if device_id and e.get("device_id") != device_id:
                continue
            if since_iso and e["occurred_at"] < since_iso:
                continue
            yield e

    def query(self, limit=50, topic_prefix=None, device_id=None, since=None) -> list[dict]:
        return [dict(e) for _, e in zip(range(limit), self._matching(topic_prefix, device_id, since), strict=False)]

    def count(self) -> int:
        return len(self._events)

    def oldest_at(self) -> str | None:
        return self._events[0]["occurred_at"] if self._events else None

    def count_by_topic(self, since=None) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in self._matching(since=since):
            counts[e["topic"]] = counts.get(e["topic"], 0) + 1
        return counts


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()
