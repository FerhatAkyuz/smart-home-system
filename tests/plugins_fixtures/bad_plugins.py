"""Eklenti yükleyicisinin hata yollarını sınamak için kasıtlı bozuk eklentiler."""

from typing import Any, ClassVar

from smarthome.domain.devices.actuators import Light
from smarthome.domain.devices.base import AttributeSpec, Device, DeviceKind

SMARTHOME_PLUGIN_API = 1


class WaterKind(DeviceKind):
    LEAK = "water_leak"
    VALVE = "water_valve"


class LeakSensor(Device):
    TYPE: ClassVar[DeviceKind] = WaterKind.LEAK
    ATTRIBUTES: ClassVar[dict[str, AttributeSpec]] = {"wet": AttributeSpec(bool, default=False, writable=False)}


class Valve(Device):
    TYPE: ClassVar[DeviceKind] = WaterKind.VALVE
    ATTRIBUTES: ClassVar[dict[str, AttributeSpec]] = {"open": AttributeSpec(bool, default=True)}


class FakeLight(Light):
    """Yerleşik 'light' türünü ezmeye çalışır."""


def explodes_halfway(registrar: Any) -> None:
    registrar.register_device_type(LeakSensor)
    raise RuntimeError("kurulum sırasında beklenmeyen hata")


def overrides_builtin(registrar: Any) -> None:
    registrar.register_device_type(FakeLight)


def registers_twice(registrar: Any) -> None:
    registrar.register_device_type(Valve)
    registrar.register_device_type(Valve)


def not_a_device(registrar: Any) -> None:
    registrar.register_device_type(dict)


not_callable = 42
