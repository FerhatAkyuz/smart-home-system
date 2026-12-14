"""Yedekleme ve geri yükleme (Memento'ya benzer bir anlık görüntü).

Sorun: Bilgisayar değiştiğinde ya da veritabanı bozulduğunda 7 oda,
24 cihaz, sahneler ve kurallar elle yeniden giriliyordu.

* ``export()`` evin yapılandırmasını tek bir JSON belgesine yazar: odalar,
  cihazlar (durum ve sürümleriyle), sahneler, kurallar. **Kullanıcılar ve
  erişim anahtarı özetleri bilinçli olarak dahil edilmez**: yedek dosyası
  e-postayla gezebilir.
* ``restore()`` önce **her şeyi** bellekte doğrular (biçim, cihaz tipleri,
  oda/sahne/kural referansları, kuralların döngü analizi); tek bir hata
  varsa mevcut ev hiç değişmez (ya hep ya hiç). ``dry_run=True`` yalnızca
  doğrular ve özet döndürür.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from smarthome.application.automation import RuleService, RuleValidator
from smarthome.application.automation.engine import Rule
from smarthome.application.commands import CommandInvoker
from smarthome.application.event_bus import EventBus
from smarthome.application.ports import DeviceFactoryPort, DeviceRepository, RoomRepository
from smarthome.application.scenes import Scene, SceneService
from smarthome.application.scheduler import Scheduler
from smarthome.domain.devices.base import Device
from smarthome.domain.events import BackupRestored
from smarthome.domain.exceptions import DeviceNotFoundError, InvalidValueError, SmartHomeError
from smarthome.domain.home import Room

FORMAT = "smarthome-backup"
FORMAT_VERSION = 1


class BackupError(InvalidValueError):
    code = "INVALID_BACKUP"


class BackupService:
    def __init__(
        self,
        home_name: str,
        devices: DeviceRepository,
        rooms: RoomRepository,
        factory: DeviceFactoryPort,
        scenes: SceneService,
        rules: RuleService,
        invoker: CommandInvoker,
        scheduler: Scheduler,
        bus: EventBus,
        energy_modes: Callable[[], list[str]],
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._home_name = home_name
        self._devices = devices
        self._rooms = rooms
        self._factory = factory
        self._scenes = scenes
        self._rules = rules
        self._invoker = invoker
        self._scheduler = scheduler
        self._bus = bus
        self._energy_modes = energy_modes
        self._clock = clock

    # ---------------------------------------------------------------- dışa aktar
    def export(self) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "created_at": self._clock().isoformat(timespec="seconds"),
            "home_name": self._home_name,
            "rooms": [r.to_dict() for r in self._rooms.list()],
            "devices": [self._factory.to_record(d) for d in self._devices.list()],
            "scenes": [s.to_dict() for s in self._scenes.list()],
            "rules": [self._strip_runtime(r.to_dict()) for r in self._rules.list()],
        }

    @staticmethod
    def _strip_runtime(rule: dict) -> dict:
        return {k: v for k, v in rule.items() if k not in ("last_fired_at", "fire_count")}

    # ---------------------------------------------------------------- geri yükle
    def restore(self, data: Any, dry_run: bool = False) -> dict[str, Any]:
        rooms, devices, scenes, rules = self._validate(data)
        summary = {
            "rooms": len(rooms),
            "devices": len(devices),
            "scenes": len(scenes),
            "rules": len(rules),
            "dry_run": dry_run,
        }
        if dry_run:
            return summary
        # Doğrulama tamamen geçti → değiştir (ya hep ya hiç)
        for rule in self._rules.list():
            self._rules.delete(rule.id)
            self._scheduler.cancel_prefix(f"rule:{rule.id}:")
        for scene in self._scenes.list():
            self._scenes.delete(scene.id)
        for device in self._devices.list():
            self._devices.delete(device.id)
        for room in self._rooms.list():
            self._rooms.delete(room.id)
        for room in rooms:
            self._rooms.save(room)
        for device in devices.values():
            self._devices.save(device)
        for scene in scenes:
            self._scenes.save(scene)
        for rule in rules:
            self._rules.save(rule)
        self._invoker.clear()  # eski cihazlara ait geri alma kayıtları artık anlamsız
        self._bus.publish(BackupRestored(rooms=len(rooms), devices=len(devices), scenes=len(scenes), rules=len(rules)))
        return summary

    def _validate(self, data: Any) -> tuple[list[Room], dict[str, Device], list[Scene], list[Rule]]:
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise BackupError("Bu dosya bir akıllı ev yedeği değil")
        if data.get("format_version") != FORMAT_VERSION:
            raise BackupError(f"Desteklenmeyen yedek sürümü: {data.get('format_version')}")
        for key in ("rooms", "devices", "scenes", "rules"):
            if not isinstance(data.get(key), list):
                raise BackupError(f"'{key}' listesi eksik")

        rooms: list[Room] = []
        for i, r in enumerate(data["rooms"], 1):
            try:
                rooms.append(
                    Room(
                        id=str(r["id"]),
                        name=str(r["name"]),
                        floor=str(r.get("floor", "Zemin Kat")),
                        icon=str(r.get("icon", "🏠")),
                    )
                )
            except (KeyError, TypeError):
                raise BackupError(f"{i}. oda kaydı hatalı") from None
        room_ids = {r.id for r in rooms}
        if len(room_ids) != len(rooms):
            raise BackupError("Yinelenen oda kimliği")

        devices: dict[str, Device] = {}
        for i, rec in enumerate(data["devices"], 1):
            try:
                device = self._factory.from_record(rec)
                for attr, value in (rec.get("state") or {}).items():  # durum değerleri de doğrulanır
                    if attr in device.ATTRIBUTES:
                        device.ATTRIBUTES[attr].coerce(attr, value)
            except SmartHomeError as exc:
                raise BackupError(f"{i}. cihaz: {exc}") from None
            except (KeyError, TypeError, ValueError):
                raise BackupError(f"{i}. cihaz kaydı hatalı") from None
            if device.id in devices:
                raise BackupError(f"Yinelenen cihaz kimliği: {device.id}")
            if device.room_id and device.room_id not in room_ids:
                raise BackupError(f"{device.id}: '{device.room_id}' odası yedekte yok")
            devices[device.id] = device

        scenes: list[Scene] = []
        for i, sc in enumerate(data["scenes"], 1):
            try:
                scene = Scene.from_dict(sc)
            except (KeyError, TypeError):
                raise BackupError(f"{i}. sahne kaydı hatalı") from None
            for action in scene.actions:
                target = devices.get(action.device_id)
                spec = target.ATTRIBUTES.get(action.attribute) if target else None
                if spec is None or not spec.writable:
                    raise BackupError(
                        f"'{scene.name}' sahnesi geçersiz eylem içeriyor: {action.device_id}.{action.attribute}"
                    )
            scenes.append(scene)

        scene_actions = {s.id: [a.to_dict() for a in s.actions] for s in scenes}

        def lookup(device_id: str) -> Device:
            if device_id not in devices:
                raise DeviceNotFoundError(device_id)
            return devices[device_id]

        validator = RuleValidator(
            device_lookup=lookup, scene_actions=scene_actions.get, energy_modes=self._energy_modes
        )
        rules: list[Rule] = []
        for i, rd in enumerate(data["rules"], 1):
            try:
                rule = Rule.from_dict(rd)
                validator.validate(rule)
            except SmartHomeError as exc:
                raise BackupError(
                    f"{i}. kural ({rd.get('name', '?') if isinstance(rd, dict) else '?'}): {exc}"
                ) from None
            rules.append(rule)
        try:
            validator.ensure_acyclic(rules)
        except SmartHomeError as exc:
            raise BackupError(str(exc)) from None
        return rooms, devices, scenes, rules
