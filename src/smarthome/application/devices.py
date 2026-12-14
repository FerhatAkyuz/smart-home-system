"""Cihaz uygulama servisi.

Cihaz üzerinde yapılan her değişikliğin üç adımı vardır:
1. Domain nesnesinde işlemi yap,
2. Repository'ye kaydet,
3. Biriken domain olaylarını EventBus'a yayınla.

Bu servis bu akışı tek yerde toplar (Single Responsibility); Command
nesneleri, otomasyon motoru ve simülatör hep bu servisi kullanır.
"""

from __future__ import annotations

from typing import Any

from smarthome.application.event_bus import EventBus
from smarthome.application.ports import DeviceRepository, RoomRepository
from smarthome.domain.devices.base import Device, Sensor
from smarthome.domain.events import DeviceHeartbeat, DeviceRegistered, DeviceRemoved
from smarthome.domain.exceptions import (
    DeviceNotFoundError,
    InvalidValueError,
    RoomNotFoundError,
    VersionConflictError,
)
from smarthome.domain.home import Room


class DeviceService:
    def __init__(self, devices: DeviceRepository, rooms: RoomRepository, bus: EventBus) -> None:
        self._devices = devices
        self._rooms = rooms
        self._bus = bus

    # ------------------------------------------------------------- sorgular
    def get(self, device_id: str) -> Device:
        device = self._devices.get(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        return device

    def list(self, room_id: str | None = None, device_type: str | None = None) -> list[Device]:
        devices = self._devices.by_room(room_id) if room_id else self._devices.list()
        if device_type:
            devices = [d for d in devices if d.type.value == device_type]
        return devices

    # ------------------------------------------------------------- komutlar
    def set_attribute(self, device_id: str, attribute: str, value: Any, expected_version: int | None = None) -> Any:
        device = self.get(device_id)
        if expected_version is not None and device.version != expected_version:
            raise VersionConflictError(device_id, expected_version, device.version)
        try:
            old = device.set_attribute(attribute, value)
        finally:
            self._commit(device)
        return old

    def writable_state(self, device_id: str) -> dict[str, Any]:
        device = self.get(device_id)
        return {k: device.get(k) for k, spec in device.ATTRIBUTES.items() if spec.writable}

    def restore_state(self, device_id: str, target: dict[str, Any], max_passes: int = 4) -> None:
        """Cihazı hedef duruma getirir (Memento'dan geri dönüş).

        Cihaz kancaları yan etki üretebilir (ör. parlaklık > 0 → ışık açılır);
        tek geçişte yazılan bir değer bir sonrakini bozabilir. Bu yüzden hedefe
        ulaşılana kadar (sabit nokta) farklı kalan öznitelikler yeniden yazılır.
        Kancalar atlanmaz: satıcı adaptörleri (Lumi, ThermoCo) her değişikliği görür.
        """
        device = self.get(device_id)
        try:
            for _ in range(max_passes):
                diffs = {k: v for k, v in target.items() if device.get(k) != v}
                if not diffs:
                    return
                for attribute, value in diffs.items():
                    device.set_attribute(attribute, value)
        finally:
            self._commit(device)
        raise InvalidValueError(f"{device_id} hedef duruma getirilemedi: {target}")  # pragma: no cover

    def report(self, device_id: str, attribute: str, value: Any) -> None:
        device = self.get(device_id)
        if not isinstance(device, Sensor):
            raise InvalidValueError(f"{device_id} bir sensör değil")
        if not device.online:  # çevrimdışı işaretli sensörden veri geldi → geri döndü
            device.set_online(True)
        device.report(attribute, value)
        self._commit(device)

    def heartbeat(self, device_id: str) -> None:
        """Durum değiştirmeyen canlılık sinyali (sağlık izleyicisi için)."""
        device = self.get(device_id)
        if not device.online:
            device.set_online(True)
            self._commit(device)
        self._bus.publish(DeviceHeartbeat(device_id=device_id))

    def apply_internal(self, device_id: str, method: str, *args: Any) -> None:
        """Salt-okunur ölçümleri günceller (ör. termostat ortam sıcaklığı)."""
        device = self.get(device_id)
        getattr(device, method)(*args)
        self._commit(device)

    def set_online(self, device_id: str, online: bool) -> None:
        device = self.get(device_id)
        device.set_online(online)
        self._commit(device)

    def register(self, device: Device) -> Device:
        if device.room_id and not self._rooms.exists(device.room_id):
            raise RoomNotFoundError(device.room_id)
        self._devices.save(device)
        self._bus.publish(DeviceRegistered(device_id=device.id, device_type=device.type.value, room_id=device.room_id))
        return device

    def remove(self, device_id: str) -> None:
        if not self._devices.delete(device_id):
            raise DeviceNotFoundError(device_id)
        self._bus.publish(DeviceRemoved(device_id=device_id))

    def rename(self, device_id: str, name: str, room_id: str | None = None) -> Device:
        device = self.get(device_id)
        if room_id is not None:
            if room_id and not self._rooms.exists(room_id):
                raise RoomNotFoundError(room_id)
            device.room_id = room_id or None
        device.name = name or device.name
        self._devices.save(device)
        return device

    def _commit(self, device: Device) -> None:
        self._devices.save(device)
        self._bus.publish_all(device.pull_events())


class RoomService:
    def __init__(self, rooms: RoomRepository, devices: DeviceRepository) -> None:
        self._rooms = rooms
        self._devices = devices

    def list(self) -> list[Room]:
        return self._rooms.list()

    def get(self, room_id: str) -> Room:
        room = self._rooms.get(room_id)
        if room is None:
            raise RoomNotFoundError(room_id)
        return room

    def create(self, name: str, floor: str = "Zemin Kat", icon: str = "🏠") -> Room:
        room = Room.create(name, floor, icon)
        base, i = room.id, 2
        while self._rooms.exists(room.id):
            room.id = f"{base}-{i}"
            i += 1
        self._rooms.save(room)
        return room

    def delete(self, room_id: str) -> None:
        self.get(room_id)
        for device in self._devices.by_room(room_id):
            device.room_id = None
            self._devices.save(device)
        self._rooms.delete(room_id)
