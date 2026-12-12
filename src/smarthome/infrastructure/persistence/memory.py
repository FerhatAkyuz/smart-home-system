"""Bellek içi repository uygulamaları — testler ve hızlı demo için."""

from __future__ import annotations

import copy
import threading
from typing import Generic, TypeVar

from smarthome.application.ports import (
    DeviceRepository,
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
