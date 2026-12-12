"""Composite deseninin ortak arayüzü.

``HomeComponent`` hem yaprak (``Device``) hem de kap (``Zone``: ev, kat, oda)
için aynı arayüzü sunar. İstemci kod, tek bir cihazla mı yoksa bütün bir
katla mı çalıştığını bilmeden ``total_power_watts()`` veya
``iter_devices()`` çağırabilir.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from smarthome.domain.devices.base import Device


class HomeComponent(ABC):
    @property
    @abstractmethod
    def component_id(self) -> str: ...

    @property
    @abstractmethod
    def display_name(self) -> str: ...

    @abstractmethod
    def iter_devices(self) -> Iterator[Device]:
        """Bu bileşenin altındaki tüm cihazları (kendisi dahil) dolaşır."""

    def total_power_watts(self) -> float:
        return round(sum(d.power_consumption_watts() for d in self.iter_devices()), 2)

    def device_count(self) -> int:
        return sum(1 for _ in self.iter_devices())

    def is_composite(self) -> bool:
        return False
