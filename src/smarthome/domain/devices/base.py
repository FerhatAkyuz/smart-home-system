"""Cihaz hiyerarşisinin temeli.

Tasarım Desenleri
-----------------
* **Template Method** — ``Device.set_attribute`` algoritmanın iskeletini
  (çevrimiçi kontrolü → öznitelik doğrulama → değer doğrulama → yazma →
  olay kaydı) sabitler; alt sınıflar yalnızca ``_validate_hook`` ve
  ``_after_change_hook`` kancalarını özelleştirir.
* **Composite (yaprak)** — ``Device`` bir ``HomeComponent``'tir.

SOLID
-----
* *Open/Closed*: Yeni cihaz eklemek için yalnızca yeni bir alt sınıf ve
  ``ATTRIBUTES`` tanımı yazmak yeterlidir; temel sınıf değişmez.
* *Liskov*: Her alt sınıf ``Device`` yerine kullanılabilir.
"""

from __future__ import annotations

import uuid
from abc import ABC
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from typing import Any, ClassVar

from smarthome.domain.component import HomeComponent
from smarthome.domain.events import (
    DeviceConnectivityChanged,
    DeviceStateChanged,
    DomainEvent,
    SensorReported,
)
from smarthome.domain.exceptions import (
    DeviceOfflineError,
    InvalidAttributeError,
    InvalidValueError,
    ReadOnlyAttributeError,
)


class DeviceKind(str, Enum):
    """Cihaz türlerinin **açık uçlu** tabanı (üyesiz Enum).

    v1.2'ye kadar ``DeviceType`` kapalı bir listeydi: yeni bir tür eklemek
    çekirdek kodu değiştirmeyi gerektiriyordu (Açık/Kapalı ilkesi ihlali).
    Üyesiz bir Enum'dan türetilebildiği için eklentiler kendi türlerini
    tanımlar ve çekirdeğe dokunmadan kaydeder::

        class AirKind(DeviceKind):
            AIR_PURIFIER = "air_purifier"
    """


class DeviceType(DeviceKind):
    """Çekirdekte yerleşik cihaz türleri."""

    LIGHT = "light"
    THERMOSTAT = "thermostat"
    DOOR_LOCK = "door_lock"
    SMART_PLUG = "smart_plug"
    CAMERA = "camera"
    BLINDS = "blinds"
    MOTION_SENSOR = "motion_sensor"
    TEMPERATURE_SENSOR = "temperature_sensor"
    SMOKE_DETECTOR = "smoke_detector"
    CONTACT_SENSOR = "contact_sensor"


class Capability(str, Enum):
    SWITCHABLE = "switchable"
    DIMMABLE = "dimmable"
    COLOR = "color"
    CLIMATE = "climate"
    LOCKABLE = "lockable"
    POSITIONABLE = "positionable"
    RECORDING = "recording"
    SENSING = "sensing"
    POWER_METERING = "power_metering"


@dataclass(frozen=True)
class AttributeSpec:
    """Bir cihaz özniteliğinin tip ve aralık sözleşmesi (Value Object)."""

    kind: type
    writable: bool = True
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] | None = None
    default: Any = None

    def coerce(self, name: str, value: Any) -> Any:
        """Değeri doğrular ve gerekiyorsa uygun tipe çevirir."""
        if self.kind is bool:
            if not isinstance(value, bool):
                raise InvalidValueError(f"'{name}' bool olmalı, gelen: {value!r}")
            return value
        if self.kind in (int, float):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise InvalidValueError(f"'{name}' sayısal olmalı, gelen: {value!r}")
            value = self.kind(value)
            if self.minimum is not None and value < self.minimum:
                raise InvalidValueError(f"'{name}' en az {self.minimum} olabilir")
            if self.maximum is not None and value > self.maximum:
                raise InvalidValueError(f"'{name}' en fazla {self.maximum} olabilir")
            return value
        if self.kind is str:
            if not isinstance(value, str):
                raise InvalidValueError(f"'{name}' metin olmalı, gelen: {value!r}")
            if self.choices is not None and value not in self.choices:
                raise InvalidValueError(f"'{name}' şu değerlerden biri olmalı: {', '.join(self.choices)}")
            return value
        return value  # pragma: no cover - bilinmeyen tipler olduğu gibi kabul edilir


class Device(HomeComponent, ABC):
    """Tüm akıllı cihazların soyut temel sınıfı."""

    TYPE: ClassVar[DeviceKind]
    CAPABILITIES: ClassVar[frozenset[Capability]] = frozenset()
    ATTRIBUTES: ClassVar[dict[str, AttributeSpec]] = {}

    def __init__(
        self,
        name: str,
        room_id: str | None = None,
        device_id: str | None = None,
        vendor: str = "generic",
        state: dict[str, Any] | None = None,
        online: bool = True,
        version: int = 0,
    ) -> None:
        #: İyimser kilitleme sürümü: yazılabilir bir öznitelik her değiştiğinde artar.
        #: Ölçümler (sıcaklık, priz yükü...) sürümü değiştirmez; kullanıcıların
        #: kararlarını etkileyen *kontrol edilebilir* durum değişince artar.
        self.version = version
        self._id = device_id or f"{self.TYPE.value}-{uuid.uuid4().hex[:8]}"
        self.name = name
        self.room_id = room_id
        self.vendor = vendor
        self._online = online
        self._state: dict[str, Any] = {k: spec.default for k, spec in self.ATTRIBUTES.items()}
        if state:
            for key, value in state.items():
                if key in self.ATTRIBUTES:
                    self._state[key] = value
        self._pending_events: list[DomainEvent] = []

    # ------------------------------------------------------------------ kimlik
    @property
    def id(self) -> str:
        return self._id

    @property
    def type(self) -> DeviceKind:
        return self.TYPE

    @property
    def online(self) -> bool:
        return self._online

    # ------------------------------------------------------ HomeComponent (yaprak)
    @property
    def component_id(self) -> str:
        return self._id

    @property
    def display_name(self) -> str:
        return self.name

    def iter_devices(self) -> Iterator[Device]:
        yield self

    # ------------------------------------------------------------- yetenekler
    def has_capability(self, capability: Capability) -> bool:
        return capability in self.CAPABILITIES

    # ------------------------------------------------------------------ durum
    def get(self, attribute: str) -> Any:
        if attribute not in self.ATTRIBUTES:
            raise InvalidAttributeError(f"{self.TYPE.value} için '{attribute}' özniteliği yok")
        return self._state[attribute]

    @property
    def state(self) -> dict[str, Any]:
        return dict(self._state)

    def set_attribute(self, attribute: str, value: Any) -> Any:
        """TEMPLATE METHOD — öznitelik yazma algoritmasının iskeleti.

        Döndürülen değer önceki değerdir (Command undo için kullanılır).
        """
        self._ensure_online()
        spec = self._spec_for(attribute)
        if not spec.writable:
            raise ReadOnlyAttributeError(f"'{attribute}' salt-okunur bir özniteliktir")
        value = spec.coerce(attribute, value)
        self._validate_hook(attribute, value)
        return self._write(attribute, value)

    def _write(self, attribute: str, value: Any) -> Any:
        old = self._state.get(attribute)
        if old == value:
            return old
        self._state[attribute] = value
        if self.ATTRIBUTES[attribute].writable:
            self.version += 1
        self._record(
            DeviceStateChanged(
                device_id=self.id,
                device_type=self.TYPE.value,
                room_id=self.room_id,
                attribute=attribute,
                old_value=old,
                new_value=value,
            )
        )
        self._after_change_hook(attribute, old, value)
        return old

    # ------------------------------------------------------------------ kancalar
    def _validate_hook(self, attribute: str, value: Any) -> None:
        """Alt sınıflar cihaza özgü iş kurallarını burada uygular."""

    def _after_change_hook(self, attribute: str, old: Any, new: Any) -> None:
        """Alt sınıflar değişiklik sonrası yan etkileri burada uygular."""

    # ---------------------------------------------------------------- bağlantı
    def set_online(self, online: bool) -> None:
        if self._online != online:
            self._online = online
            self._record(DeviceConnectivityChanged(device_id=self.id, online=online))

    def _ensure_online(self) -> None:
        if not self._online:
            raise DeviceOfflineError(self.id)

    def _spec_for(self, attribute: str) -> AttributeSpec:
        try:
            return self.ATTRIBUTES[attribute]
        except KeyError:
            raise InvalidAttributeError(
                f"{self.TYPE.value} için '{attribute}' özniteliği yok. Geçerli: {', '.join(self.ATTRIBUTES)}"
            ) from None

    # ------------------------------------------------------------------ enerji
    def power_consumption_watts(self) -> float:
        """Anlık güç tüketimi (W). Varsayılan: bekleme gücü."""
        return 0.5 if self._online else 0.0

    # ------------------------------------------------------------------ olaylar
    def _record(self, event: DomainEvent) -> None:
        self._pending_events.append(event)

    def pull_events(self) -> list[DomainEvent]:
        events, self._pending_events = self._pending_events, []
        return events

    # ------------------------------------------------------------------ çıktı
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.TYPE.value,
            "room_id": self.room_id,
            "vendor": self.vendor,
            "online": self.online,
            "capabilities": sorted(c.value for c in self.CAPABILITIES),
            "state": self.state,
            "power_watts": self.power_consumption_watts(),
            "version": self.version,
        }

    def __repr__(self) -> str:  # pragma: no cover
        return f"<{type(self).__name__} id={self.id} name={self.name!r}>"


class SwitchableMixin:
    """Açılıp kapatılabilen cihazlar için ortak davranış (ISP — küçük arayüz)."""

    def turn_on(self) -> Any:
        return self.set_attribute("power", True)  # type: ignore[attr-defined]

    def turn_off(self) -> Any:
        return self.set_attribute("power", False)  # type: ignore[attr-defined]

    def toggle(self) -> Any:
        return self.set_attribute("power", not self.get("power"))  # type: ignore[attr-defined]

    @property
    def is_on(self) -> bool:
        return bool(self.get("power"))  # type: ignore[attr-defined]


class Sensor(Device, ABC):
    """Sensörler: öznitelikleri dışarıdan yazılamaz, yalnızca ``report`` ile güncellenir."""

    def report(self, attribute: str, value: Any) -> None:
        self._ensure_online()
        spec = self._spec_for(attribute)
        value = spec.coerce(attribute, value)
        self._state[attribute] = value
        self._record(
            SensorReported(
                device_id=self.id,
                device_type=self.TYPE.value,
                room_id=self.room_id,
                attribute=attribute,
                value=value,
            )
        )

    def power_consumption_watts(self) -> float:
        return 0.1 if self.online else 0.0
