"""Ortak test fikstürleri."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from smarthome.application.devices import DeviceService, RoomService
from smarthome.application.event_bus import EventBus
from smarthome.domain.devices import (
    ContactSensor,
    DoorLock,
    Light,
    MotionSensor,
    SmartPlug,
    SmokeDetector,
    TemperatureSensor,
    Thermostat,
)
from smarthome.domain.events import DomainEvent
from smarthome.domain.home import Room
from smarthome.infrastructure.persistence.memory import (
    InMemoryDeviceRepository,
    InMemoryRoomRepository,
)


@dataclass
class Env:
    bus: EventBus
    devices: DeviceService
    rooms: RoomService
    device_repo: InMemoryDeviceRepository
    room_repo: InMemoryRoomRepository
    events: list[DomainEvent]


@pytest.fixture
def env() -> Env:
    bus = EventBus()
    device_repo = InMemoryDeviceRepository()
    room_repo = InMemoryRoomRepository()
    for room in (Room.create("Salon"), Room.create("Mutfak"), Room.create("Yatak Odası", floor="1. Kat")):
        room_repo.save(room)
    devices = DeviceService(device_repo, room_repo, bus)
    seen: list[DomainEvent] = []
    bus.subscribe("*", seen.append)
    for d in (
        Light("Salon Avize", room_id="salon", device_id="light-salon"),
        Light("Mutfak Lamba", room_id="mutfak", device_id="light-mutfak"),
        Light("Başucu", room_id="yatak-odasi", device_id="light-yatak"),
        Thermostat("Termostat", room_id="salon", device_id="thermo"),
        DoorLock("Ön Kapı", room_id="salon", device_id="lock-front"),
        SmartPlug("TV Prizi", room_id="salon", device_id="plug-tv"),
        MotionSensor("Salon Hareket", room_id="salon", device_id="motion-salon"),
        ContactSensor("Ön Kapı Kontak", room_id="salon", device_id="contact-front"),
        SmokeDetector("Mutfak Duman", room_id="mutfak", device_id="smoke-kitchen"),
        TemperatureSensor("Salon Sıcaklık", room_id="salon", device_id="temp-salon"),
    ):
        devices.register(d)
    seen.clear()
    return Env(bus, devices, RoomService(room_repo, device_repo), device_repo, room_repo, seen)
