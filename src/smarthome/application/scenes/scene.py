"""Sahne (Scene) — birden çok cihaz ayarının tek isimle uygulanması.

Desenler
--------
* **Builder** — ``SceneBuilder`` akıcı (fluent) bir API ile karmaşık sahne
  nesnesini adım adım kurar ve ``build()`` sırasında doğrular::

      SceneBuilder("Film Gecesi", devices)
          .icon("🎬")
          .dim_lights_in_room("salon", 15)
          .set("plug-tv", "power", True)
          .close_blinds()
          .build()

* **Prototype** — ``Scene.clone()`` var olan bir sahneyi kopyalayıp
  üzerinde değişiklik yaparak yeni sahne türetmeyi sağlar.
* Aktivasyon bir ``MacroCommand`` olarak çalıştırılır → **tek tıkla geri
  alınabilir**.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from typing import Any

from smarthome.application.commands import CommandInvoker, MacroCommand, SetAttributeCommand
from smarthome.application.devices import DeviceService
from smarthome.application.event_bus import EventBus
from smarthome.application.ports import KeyValueStore
from smarthome.domain.devices.base import Capability, DeviceType
from smarthome.domain.events import SceneActivated
from smarthome.domain.exceptions import InvalidValueError, SceneNotFoundError


@dataclass(frozen=True)
class SceneAction:
    device_id: str
    attribute: str
    value: Any

    def to_dict(self) -> dict:
        return {"device_id": self.device_id, "attribute": self.attribute, "value": self.value}


@dataclass
class Scene:
    id: str
    name: str
    icon: str = "✨"
    actions: list[SceneAction] = field(default_factory=list)

    def clone(self, new_name: str) -> "Scene":
        """PROTOTYPE — derin kopya ile yeni kimlikli sahne üretir."""
        duplicate = copy.deepcopy(self)
        duplicate.id = uuid.uuid4().hex[:10]
        duplicate.name = new_name
        return duplicate

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "icon": self.icon,
            "actions": [a.to_dict() for a in self.actions],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Scene":
        return cls(
            id=data["id"],
            name=data["name"],
            icon=data.get("icon", "✨"),
            actions=[SceneAction(**a) for a in data.get("actions", [])],
        )


class SceneBuilder:
    def __init__(self, name: str, devices: DeviceService) -> None:
        self._name = name
        self._icon = "✨"
        self._id: str | None = None
        self._devices = devices
        self._actions: dict[tuple[str, str], SceneAction] = {}  # aynı ayar iki kez eklenirse sonuncusu kazanır

    def with_id(self, scene_id: str) -> "SceneBuilder":
        self._id = scene_id
        return self

    def icon(self, icon: str) -> "SceneBuilder":
        self._icon = icon
        return self

    def set(self, device_id: str, attribute: str, value: Any) -> "SceneBuilder":
        self._actions[(device_id, attribute)] = SceneAction(device_id, attribute, value)
        return self

    def _for_each(self, device_type: DeviceType, room_id: str | None, attribute: str, value: Any) -> "SceneBuilder":
        for d in self._devices.list(room_id=room_id, device_type=device_type.value):
            self.set(d.id, attribute, value)
        return self

    def turn_off_all_lights(self, room_id: str | None = None) -> "SceneBuilder":
        return self._for_each(DeviceType.LIGHT, room_id, "power", False)

    def turn_on_all_lights(self, room_id: str | None = None) -> "SceneBuilder":
        return self._for_each(DeviceType.LIGHT, room_id, "power", True)

    def dim_lights_in_room(self, room_id: str | None, brightness: int) -> "SceneBuilder":
        return self._for_each(DeviceType.LIGHT, room_id, "brightness", brightness)

    def lock_all_doors(self) -> "SceneBuilder":
        return self._for_each(DeviceType.DOOR_LOCK, None, "locked", True)

    def close_blinds(self, room_id: str | None = None) -> "SceneBuilder":
        return self._for_each(DeviceType.BLINDS, room_id, "position", 0)

    def open_blinds(self, room_id: str | None = None) -> "SceneBuilder":
        return self._for_each(DeviceType.BLINDS, room_id, "position", 100)

    def set_temperature(self, celsius: float) -> "SceneBuilder":
        return self._for_each(DeviceType.THERMOSTAT, None, "target_temperature", celsius)

    def build(self) -> Scene:
        if not self._name.strip():
            raise InvalidValueError("Sahne adı boş olamaz")
        if not self._actions:
            raise InvalidValueError("Sahne en az bir eylem içermeli")
        for action in self._actions.values():
            device = self._devices.get(action.device_id)  # var mı?
            spec = device.ATTRIBUTES.get(action.attribute)
            if spec is None or not spec.writable:
                raise InvalidValueError(f"{action.device_id}.{action.attribute} sahnede kullanılamaz")
            spec.coerce(action.attribute, action.value)
        return Scene(
            id=self._id or uuid.uuid4().hex[:10],
            name=self._name.strip(),
            icon=self._icon,
            actions=list(self._actions.values()),
        )


class SceneService:
    NAMESPACE = "scenes"

    def __init__(self, store: KeyValueStore, devices: DeviceService, invoker: CommandInvoker, bus: EventBus) -> None:
        self._store = store
        self._devices = devices
        self._invoker = invoker
        self._bus = bus

    def builder(self, name: str) -> SceneBuilder:
        return SceneBuilder(name, self._devices)

    def save(self, scene: Scene) -> Scene:
        self._store.put(self.NAMESPACE, scene.id, scene.to_dict())
        return scene

    def list(self) -> list[Scene]:
        return [Scene.from_dict(v) for v in self._store.all(self.NAMESPACE).values()]

    def get(self, scene_id: str) -> Scene:
        data = self._store.get(self.NAMESPACE, scene_id)
        if data is None:
            raise SceneNotFoundError(f"Sahne bulunamadı: {scene_id}")
        return Scene.from_dict(data)

    def delete(self, scene_id: str) -> None:
        if not self._store.remove(self.NAMESPACE, scene_id):
            raise SceneNotFoundError(f"Sahne bulunamadı: {scene_id}")

    def duplicate(self, scene_id: str, new_name: str) -> Scene:
        return self.save(self.get(scene_id).clone(new_name))

    def activate(self, scene_id: str, actor: str = "system") -> MacroCommand:
        scene = self.get(scene_id)
        macro = MacroCommand(
            scene.name,
            [SetAttributeCommand(self._devices, a.device_id, a.attribute, a.value) for a in scene.actions],
            best_effort=True,  # çevrimdışı bir cihaz tüm sahneyi bozmasın
        )
        self._invoker.execute(macro, actor=actor)
        self._bus.publish(SceneActivated(scene_id=scene.id, scene_name=scene.name))
        return macro


def default_scenes(service: SceneService) -> list[Scene]:
    """Hazır gelen örnek sahneler."""
    devices = service._devices  # noqa: SLF001 - fabrika fonksiyonu aynı modülde
    has = lambda t: bool(devices.list(device_type=t.value))  # noqa: E731
    scenes: list[Scene] = []
    if has(DeviceType.LIGHT):
        b = service.builder("İyi Geceler").with_id("good-night").icon("🌙").turn_off_all_lights()
        if has(DeviceType.DOOR_LOCK):
            b.lock_all_doors()
        if has(DeviceType.THERMOSTAT):
            b.set_temperature(19)
        scenes.append(b.build())

        b = service.builder("Günaydın").with_id("good-morning").icon("☀️").open_blinds()
        b.turn_on_all_lights("mutfak") if devices.list(room_id="mutfak") else b.turn_on_all_lights()
        if has(DeviceType.THERMOSTAT):
            b.set_temperature(22)
        scenes.append(b.build())

        b = service.builder("Film Gecesi").with_id("movie-night").icon("🎬")
        b.dim_lights_in_room("salon", 15).close_blinds("salon")
        for plug in devices.list(device_type=DeviceType.SMART_PLUG.value):
            if plug.has_capability(Capability.SWITCHABLE) and "tv" in plug.id:
                b.set(plug.id, "power", True)
        scenes.append(b.build())
    return [service.save(s) for s in scenes]
