"""Portlar (Hexagonal Architecture).

Uygulama katmanı yalnızca bu soyut arayüzlere bağımlıdır (Dependency
Inversion Principle). Somut uygulamalar ``infrastructure`` katmanındadır:
bellek içi, SQLite vb. Test ederken sahte (fake) uygulamalar takılabilir.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Generic, Iterable, TypeVar

from smarthome.domain.devices.base import Device
from smarthome.domain.home import Room
from smarthome.domain.users import User

T = TypeVar("T")


class Repository(ABC, Generic[T]):
    """Genel Repository arayüzü."""

    @abstractmethod
    def get(self, entity_id: str) -> T | None: ...

    @abstractmethod
    def list(self) -> list[T]: ...

    @abstractmethod
    def save(self, entity: T) -> None: ...

    @abstractmethod
    def delete(self, entity_id: str) -> bool: ...

    def save_all(self, entities: Iterable[T]) -> None:
        for e in entities:
            self.save(e)

    def exists(self, entity_id: str) -> bool:
        return self.get(entity_id) is not None


class DeviceRepository(Repository[Device], ABC):
    def by_room(self, room_id: str) -> list[Device]:
        return [d for d in self.list() if d.room_id == room_id]


class RoomRepository(Repository[Room], ABC):
    pass


class UserRepository(Repository[User], ABC):
    def by_token(self, token: str) -> User | None:
        return next((u for u in self.list() if u.verify_token(token)), None)


class KeyValueStore(ABC):
    """Kural, sahne gibi JSON-serileştirilebilir kayıtlar için basit depo."""

    @abstractmethod
    def put(self, namespace: str, key: str, value: dict) -> None: ...

    @abstractmethod
    def get(self, namespace: str, key: str) -> dict | None: ...

    @abstractmethod
    def all(self, namespace: str) -> dict[str, dict]: ...

    @abstractmethod
    def remove(self, namespace: str, key: str) -> bool: ...


class DeviceFactoryPort(ABC):
    """Cihaz tipine (ve satıcıya) göre doğru ``Device`` alt sınıfını üretir."""

    @abstractmethod
    def create(self, device_type: str, name: str, room_id: str | None = None,
               vendor: str = "generic", device_id: str | None = None) -> Device: ...

    @abstractmethod
    def catalog(self) -> list[dict]:
        """Desteklenen tip/satıcı kombinasyonları."""


class NotificationChannel(ABC):
    """Bildirimin fiziksel olarak iletildiği kanal (e-posta, SMS, push...)."""

    name: str = "channel"

    @abstractmethod
    def send(self, title: str, message: str, severity: str) -> None: ...
