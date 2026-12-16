"""Varlık (presence) takibi — evde kim var?

``Household`` bir *aggregate root*'tur: hanede yaşayan kişileri
(``Resident``) ve her birinin evde olup olmadığını tutar. Konum bilgisi
farklı kaynaklardan gelebilir (telefon geofence, Wi-Fi'ye bağlanma, elle
bildirim); kaynak sadece kayıt amaçlıdır, karar mantığı aynıdır.

İki tür alan olayı üretilir:

* ``PresenceChanged`` — tek bir kişi geldi/gitti,
* ``HomeOccupancyChanged`` — evin **tamamı** boşaldı ya da ilk kişi geldi.

İkinci olay, "son kişi çıkınca alarmı kur" gibi ev düzeyi otomasyonların
tetikleyicisidir. Aynı durumu tekrar bildirmek (ör. evdeyken tekrar
"evdeyim" demek) olay üretmez — idempotent'tir.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from smarthome.domain.events import DomainEvent, HomeOccupancyChanged, PresenceChanged
from smarthome.domain.exceptions import InvalidValueError, ResidentNotFoundError

PRESENCE_SOURCES = ("manual", "geofence", "wifi", "simulation", "restore")


@dataclass
class Resident:
    user_id: str
    name: str
    home: bool = True
    since: datetime | None = None
    source: str = "manual"

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "name": self.name,
            "home": self.home,
            "since": self.since.isoformat() if self.since else None,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Resident:
        since = data.get("since")
        return cls(
            user_id=data["user_id"],
            name=data["name"],
            home=bool(data.get("home", True)),
            since=datetime.fromisoformat(since) if since else None,
            source=data.get("source", "manual"),
        )


class Household:
    """Hanedeki kişiler ve evin dolu/boş durumu."""

    def __init__(self, residents: list[Resident] | None = None) -> None:
        self._residents: dict[str, Resident] = {r.user_id: r for r in residents or []}

    # ----------------------------------------------------------------- sorgu
    @property
    def residents(self) -> list[Resident]:
        return list(self._residents.values())

    @property
    def occupied(self) -> bool:
        return any(r.home for r in self._residents.values())

    @property
    def home_count(self) -> int:
        return sum(1 for r in self._residents.values() if r.home)

    def get(self, user_id: str) -> Resident:
        resident = self._residents.get(user_id)
        if resident is None:
            raise ResidentNotFoundError(f"Hane üyesi bulunamadı: {user_id}")
        return resident

    # ---------------------------------------------------------------- komut
    def add(self, resident: Resident) -> None:
        self._residents.setdefault(resident.user_id, resident)

    def remove(self, user_id: str) -> None:
        self._residents.pop(user_id, None)

    def update(self, user_id: str, home: bool, source: str, at: datetime) -> list[DomainEvent]:
        """Kişinin durumunu günceller; değişiklik yoksa olay üretmez."""
        if source not in PRESENCE_SOURCES:
            raise InvalidValueError(f"Kaynak şunlardan biri olmalı: {', '.join(PRESENCE_SOURCES)}")
        resident = self.get(user_id)
        if resident.home == home:
            return []
        was_occupied = self.occupied
        resident.home, resident.since, resident.source = home, at, source
        events: list[DomainEvent] = [PresenceChanged(user_id=user_id, name=resident.name, home=home, source=source)]
        if was_occupied != self.occupied:
            events.append(
                HomeOccupancyChanged(occupied=self.occupied, residents_home=self.home_count, last_user_id=user_id)
            )
        return events

    def to_dict(self) -> dict:
        return {
            "occupied": self.occupied,
            "home_count": self.home_count,
            "residents": [r.to_dict() for r in self._residents.values()],
        }
