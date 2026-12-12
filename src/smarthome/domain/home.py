"""Ev topolojisi — Composite deseni.

    Home (Zone) ─┬─ Floor (Zone) ─┬─ Room (Zone) ─┬─ Light (Device)
                 │                │               └─ Thermostat (Device)
                 │                └─ Room ...
                 └─ Floor ...

``Zone`` kompozit düğümdür; ``Device`` yapraktır. İkisi de ``HomeComponent``
arayüzünü uygular, böylece "tüm evin gücü" ile "bir lambanın gücü" aynı
çağrıyla hesaplanır.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from smarthome.domain.component import HomeComponent
from smarthome.domain.devices.base import Device, DeviceType


def slugify(text: str) -> str:
    text = text.replace("ı", "i").replace("İ", "i")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "room"


@dataclass
class Room:
    """Oda varlığı (Entity). Kalıcı olarak saklanan bilgi budur."""

    id: str
    name: str
    floor: str = "Zemin Kat"
    icon: str = "🏠"

    @classmethod
    def create(cls, name: str, floor: str = "Zemin Kat", icon: str = "🏠") -> Room:
        return cls(id=slugify(name), name=name, floor=floor, icon=icon)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "floor": self.floor, "icon": self.icon}


class Zone(HomeComponent):
    """Kompozit düğüm: çocukları ``HomeComponent`` olan herhangi bir alan."""

    def __init__(self, zone_id: str, name: str, kind: str = "zone") -> None:
        self._id = zone_id
        self._name = name
        self.kind = kind
        self._children: list[HomeComponent] = []

    @property
    def component_id(self) -> str:
        return self._id

    @property
    def display_name(self) -> str:
        return self._name

    @property
    def children(self) -> tuple[HomeComponent, ...]:
        return tuple(self._children)

    def add(self, component: HomeComponent) -> Zone:
        self._children.append(component)
        return self

    def remove(self, component: HomeComponent) -> None:
        self._children.remove(component)

    def is_composite(self) -> bool:
        return True

    def iter_devices(self) -> Iterator[Device]:
        for child in self._children:
            yield from child.iter_devices()

    def find(self, component_id: str) -> HomeComponent | None:
        if self._id == component_id:
            return self
        for child in self._children:
            if child.component_id == component_id:
                return child
            if isinstance(child, Zone):
                found = child.find(component_id)
                if found is not None:
                    return found
        return None

    def devices_of_type(self, device_type: DeviceType) -> list[Device]:
        return [d for d in self.iter_devices() if d.type == device_type]

    def to_tree(self) -> dict:
        return {
            "id": self._id,
            "name": self._name,
            "kind": self.kind,
            "device_count": self.device_count(),
            "power_watts": self.total_power_watts(),
            "children": [
                c.to_tree() if isinstance(c, Zone) else {"id": c.component_id, "name": c.display_name, "kind": "device"}
                for c in self._children
            ],
        }


def build_home_tree(home_name: str, rooms: Iterable[Room], devices: Iterable[Device]) -> Zone:
    """Odalar ve cihazlardan Home → Floor → Room → Device ağacını kurar."""
    home = Zone("home", home_name, kind="home")
    floors: dict[str, Zone] = {}
    room_zones: dict[str, Zone] = {}
    for room in rooms:
        floor = floors.get(room.floor)
        if floor is None:
            floor = Zone(f"floor:{slugify(room.floor)}", room.floor, kind="floor")
            floors[room.floor] = floor
            home.add(floor)
        zone = Zone(room.id, room.name, kind="room")
        room_zones[room.id] = zone
        floor.add(zone)
    unassigned: Zone | None = None
    for device in devices:
        target = room_zones.get(device.room_id or "")
        if target is None:
            if unassigned is None:
                unassigned = Zone("unassigned", "Atanmamış", kind="room")
                home.add(unassigned)
            target = unassigned
        target.add(device)
    return home
