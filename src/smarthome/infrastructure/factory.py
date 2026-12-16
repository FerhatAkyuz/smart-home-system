"""DeviceFactory — Factory + Registry deseni.

İstemci, somut sınıfları bilmeden yalnızca ``("light", "lumi")`` gibi bir
tip/satıcı çifti vererek cihaz üretir. Yeni bir satıcı entegrasyonu
eklemek için ``register`` çağrısı yeterlidir; mevcut kod değişmez
(Open/Closed). Fabrika aynı zamanda kalıcılık katmanı için kayıt ↔ nesne
dönüşümünü (``to_record`` / ``from_record``) üstlenir.
"""

from __future__ import annotations

from typing import Any

from smarthome.application.ports import DeviceFactoryPort
from smarthome.domain.devices import (
    Blinds,
    Camera,
    ContactSensor,
    Device,
    DeviceKind,
    DeviceType,
    DoorLock,
    Light,
    MotionSensor,
    SmartPlug,
    SmokeDetector,
    TemperatureSensor,
    Thermostat,
)
from smarthome.domain.exceptions import UnknownDeviceTypeError
from smarthome.infrastructure.vendors.lumi import LumiLightAdapter
from smarthome.infrastructure.vendors.thermoco import ThermoCoThermostatAdapter

GENERIC = "generic"


def _type_key(device_type: DeviceKind | str) -> str:
    return device_type.value if isinstance(device_type, DeviceKind) else str(device_type)


class DeviceFactory(DeviceFactoryPort):
    def __init__(self) -> None:
        self._registry: dict[tuple[str, str], type[Device]] = {}

    def register(self, device_type: DeviceKind | str, cls: type[Device], vendor: str = GENERIC) -> None:
        self._registry[(_type_key(device_type), vendor)] = cls

    def is_registered(self, device_type: DeviceKind | str, vendor: str = GENERIC) -> bool:
        return (_type_key(device_type), vendor) in self._registry

    def types(self) -> set[str]:
        return {t for t, _ in self._registry}

    def _resolve(self, device_type: str, vendor: str) -> type[Device]:
        dtype = _type_key(device_type)
        if dtype not in self.types():
            raise UnknownDeviceTypeError(f"Bilinmeyen cihaz tipi: {device_type}")
        cls = self._registry.get((dtype, vendor))
        if cls is None:
            raise UnknownDeviceTypeError(f"'{vendor}' satıcısı için '{device_type}' desteklenmiyor")
        return cls

    def create(
        self,
        device_type: str,
        name: str,
        room_id: str | None = None,
        vendor: str = GENERIC,
        device_id: str | None = None,
        **kwargs: Any,
    ) -> Device:
        cls = self._resolve(device_type, vendor)
        return cls(name=name, room_id=room_id, device_id=device_id, **kwargs)

    def catalog(self) -> list[dict]:
        return [
            {
                "type": t,
                "vendor": v,
                "class": cls.__name__,
                "attributes": {
                    k: {
                        "type": s.kind.__name__,
                        "writable": s.writable,
                        "min": s.minimum,
                        "max": s.maximum,
                        "choices": list(s.choices) if s.choices else None,
                    }
                    for k, s in cls.ATTRIBUTES.items()
                },
            }
            for (t, v), cls in sorted(self._registry.items())
        ]

    # ------------------------------------------------------- kalıcılık eşleme
    def to_record(self, device: Device) -> dict:
        return {
            "id": device.id,
            "type": device.type.value,
            "vendor": device.vendor,
            "name": device.name,
            "room_id": device.room_id,
            "online": device.online,
            "state": device.state,
            "version": device.version,
        }

    def from_record(self, record: dict) -> Device:
        cls = self._resolve(record["type"], record.get("vendor", GENERIC))
        return cls(
            name=record["name"],
            room_id=record.get("room_id"),
            device_id=record["id"],
            state=record.get("state") or {},
            online=bool(record.get("online", True)),
            version=int(record.get("version") or 0),
        )


def default_factory() -> DeviceFactory:
    factory = DeviceFactory()
    for cls in (
        Light,
        Thermostat,
        DoorLock,
        SmartPlug,
        Camera,
        Blinds,
        MotionSensor,
        TemperatureSensor,
        SmokeDetector,
        ContactSensor,
    ):
        factory.register(cls.TYPE, cls)
    factory.register(DeviceType.LIGHT, LumiLightAdapter, vendor="lumi")
    factory.register(DeviceType.THERMOSTAT, ThermoCoThermostatAdapter, vendor="thermoco")
    return factory
