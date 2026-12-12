"""Sensör cihazları: hareket, sıcaklık/nem, duman, kapı/pencere kontağı."""

from __future__ import annotations

from smarthome.domain.devices.base import AttributeSpec, Capability, DeviceType, Sensor


class MotionSensor(Sensor):
    TYPE = DeviceType.MOTION_SENSOR
    CAPABILITIES = frozenset({Capability.SENSING})
    ATTRIBUTES = {"motion": AttributeSpec(bool, default=False, writable=False)}


class TemperatureSensor(Sensor):
    TYPE = DeviceType.TEMPERATURE_SENSOR
    CAPABILITIES = frozenset({Capability.SENSING})
    ATTRIBUTES = {
        "temperature": AttributeSpec(float, minimum=-40, maximum=85, default=21.0, writable=False),
        "humidity": AttributeSpec(float, minimum=0, maximum=100, default=45.0, writable=False),
    }


class SmokeDetector(Sensor):
    TYPE = DeviceType.SMOKE_DETECTOR
    CAPABILITIES = frozenset({Capability.SENSING})
    ATTRIBUTES = {"smoke": AttributeSpec(bool, default=False, writable=False)}


class ContactSensor(Sensor):
    """Kapı/pencere açık-kapalı sensörü."""

    TYPE = DeviceType.CONTACT_SENSOR
    CAPABILITIES = frozenset({Capability.SENSING})
    ATTRIBUTES = {"open": AttributeSpec(bool, default=False, writable=False)}
