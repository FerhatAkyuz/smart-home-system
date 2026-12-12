"""Enerji modları — Strategy deseni.

Her strateji, evdeki cihazlara bakarak bir **eylem planı** (komut listesi)
üretir. ``EnergyManager`` (context) seçili stratejiyi çalışma zamanında
değiştirebilir; plan bir ``MacroCommand`` olarak yürütüldüğü için mod
değişikliği de geri alınabilir.

Yeni bir mod eklemek (ör. "Tatil") için sadece yeni bir ``EnergyStrategy``
alt sınıfı yazmak ve kaydetmek yeterlidir (Open/Closed).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from smarthome.application.commands import Command, CommandInvoker, MacroCommand, SetAttributeCommand
from smarthome.application.devices import DeviceService
from smarthome.application.event_bus import EventBus
from smarthome.domain.devices.base import Device, DeviceType
from smarthome.domain.events import EnergyModeChanged
from smarthome.domain.exceptions import InvalidValueError

if TYPE_CHECKING:  # pragma: no cover
    from smarthome.application.energy.meter import EnergyMeter


class EnergyStrategy(ABC):
    key: str
    label: str
    description: str

    @abstractmethod
    def plan(self, devices: list[Device], service: DeviceService) -> list[Command]:
        """Bu mod için uygulanacak komutları üretir."""

    @staticmethod
    def _set(service: DeviceService, device: Device, attribute: str, value) -> Command | None:
        if not device.online or device.get(attribute) == value:
            return None
        return SetAttributeCommand(service, device.id, attribute, value)

    def _collect(self, *commands: Command | None) -> list[Command]:
        return [c for c in commands if c is not None]


class ComfortStrategy(EnergyStrategy):
    key, label = "comfort", "Konfor"
    description = "Termostat 22°C, otomatik mod. Işıklara dokunulmaz."

    def plan(self, devices, service):
        cmds: list[Command | None] = []
        for d in devices:
            if d.type == DeviceType.THERMOSTAT:
                cmds += [self._set(service, d, "mode", "auto"), self._set(service, d, "target_temperature", 22.0)]
        return self._collect(*cmds)


class EcoStrategy(EnergyStrategy):
    key, label = "eco", "Eko"
    description = "Termostat eko modda 20°C, açık ışıklar en fazla %60 parlaklık."

    MAX_BRIGHTNESS = 60

    def plan(self, devices, service):
        cmds: list[Command | None] = []
        for d in devices:
            if d.type == DeviceType.THERMOSTAT:
                cmds += [self._set(service, d, "mode", "eco"), self._set(service, d, "target_temperature", 20.0)]
            elif d.type == DeviceType.LIGHT and d.get("power") and d.get("brightness") > self.MAX_BRIGHTNESS:
                cmds.append(self._set(service, d, "brightness", self.MAX_BRIGHTNESS))
        return self._collect(*cmds)


class AwayStrategy(EnergyStrategy):
    key, label = "away", "Dışarıda"
    description = "Tüm ışıklar ve prizler kapanır, termostat 16°C eko, kapılar kilitlenir, kameralar kayda başlar."

    def plan(self, devices, service):
        cmds: list[Command | None] = []
        for d in devices:
            if d.type in (DeviceType.LIGHT, DeviceType.SMART_PLUG):
                cmds.append(self._set(service, d, "power", False))
            elif d.type == DeviceType.THERMOSTAT:
                cmds += [self._set(service, d, "mode", "eco"), self._set(service, d, "target_temperature", 16.0)]
            elif d.type == DeviceType.DOOR_LOCK:
                cmds.append(self._set(service, d, "locked", True))
            elif d.type == DeviceType.CAMERA and d.get("power"):
                cmds.append(self._set(service, d, "recording", True))
        return self._collect(*cmds)


class NightStrategy(EnergyStrategy):
    key, label = "night", "Gece"
    description = "Işıklar kapanır, termostat 19°C, kapılar kilitlenir, panjurlar kapanır."

    def plan(self, devices, service):
        cmds: list[Command | None] = []
        for d in devices:
            if d.type == DeviceType.LIGHT:
                cmds.append(self._set(service, d, "power", False))
            elif d.type == DeviceType.THERMOSTAT:
                cmds.append(self._set(service, d, "target_temperature", 19.0))
            elif d.type == DeviceType.DOOR_LOCK:
                cmds.append(self._set(service, d, "locked", True))
            elif d.type == DeviceType.BLINDS:
                cmds.append(self._set(service, d, "position", 0))
        return self._collect(*cmds)


class EnergyManager:
    """Strategy context'i + enerji raporlama ve zaman serisi örnekleme."""

    def __init__(
        self,
        devices: DeviceService,
        invoker: CommandInvoker,
        bus: EventBus,
        tariff_per_kwh: float = 2.6,
        history_size: int = 360,
        meter: "EnergyMeter | None" = None,
    ) -> None:
        self.meter = meter
        self._devices = devices
        self._invoker = invoker
        self._bus = bus
        self.tariff_per_kwh = tariff_per_kwh
        self._strategies: dict[str, EnergyStrategy] = {}
        self._current = "comfort"
        self._samples: deque[dict] = deque(maxlen=history_size)
        for s in (ComfortStrategy(), EcoStrategy(), AwayStrategy(), NightStrategy()):
            self.register(s)

    def register(self, strategy: EnergyStrategy) -> None:
        self._strategies[strategy.key] = strategy

    @property
    def current_mode(self) -> str:
        return self._current

    def strategies(self) -> list[dict]:
        return [
            {"key": s.key, "label": s.label, "description": s.description, "active": s.key == self._current}
            for s in self._strategies.values()
        ]

    def apply(self, key: str, actor: str = "system") -> MacroCommand:
        strategy = self._strategies.get(key)
        if strategy is None:
            raise InvalidValueError(f"Bilinmeyen enerji modu: {key}. Geçerli: {', '.join(self._strategies)}")
        macro = MacroCommand(f"Enerji modu: {strategy.label}", strategy.plan(self._devices.list(), self._devices),
                             best_effort=True)
        self._invoker.execute(macro, actor=actor)
        old, self._current = self._current, key
        if old != key:
            self._bus.publish(EnergyModeChanged(old_mode=old, new_mode=key))
        return macro

    # ------------------------------------------------------------- raporlama
    def report(self) -> dict:
        devices = self._devices.list()
        total = round(sum(d.power_consumption_watts() for d in devices), 2)
        by_room: dict[str, float] = defaultdict(float)
        by_type: dict[str, float] = defaultdict(float)
        for d in devices:
            w = d.power_consumption_watts()
            by_room[d.room_id or "unassigned"] += w
            by_type[d.type.value] += w
        daily_kwh = total * 24 / 1000
        top = sorted(devices, key=lambda d: d.power_consumption_watts(), reverse=True)[:5]
        measured = None
        if self.meter is not None:
            today = self.meter.today_kwh()
            projected = self.meter.projected_daily_kwh()
            measured = {
                "today_kwh": round(today, 4),
                "today_cost": round(today * self.tariff_per_kwh, 2),
                "total_kwh": round(self.meter.total_kwh(), 4),
                "projected_daily_kwh": round(projected, 3) if projected is not None else None,
                "projected_daily_cost": round(projected * self.tariff_per_kwh, 2) if projected is not None else None,
                "by_device": self.meter.device_kwh(top=8),
            }
            if projected is not None:  # ölçüme dayalı tahmin, anlık güç × 24'ten daha doğrudur
                daily_kwh = projected
        return {
            "measured": measured,
            "mode": self._current,
            "total_watts": total,
            "estimated_daily_kwh": round(daily_kwh, 3),
            "estimated_daily_cost": round(daily_kwh * self.tariff_per_kwh, 2),
            "estimated_monthly_cost": round(daily_kwh * 30 * self.tariff_per_kwh, 2),
            "tariff_per_kwh": self.tariff_per_kwh,
            "by_room": {k: round(v, 2) for k, v in sorted(by_room.items(), key=lambda kv: -kv[1])},
            "by_type": {k: round(v, 2) for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])},
            "top_consumers": [{"id": d.id, "name": d.name, "watts": d.power_consumption_watts()} for d in top],
        }

    def sample(self) -> dict:
        point = {
            "t": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "watts": round(sum(d.power_consumption_watts() for d in self._devices.list()), 2),
        }
        self._samples.append(point)
        return point

    def history(self) -> list[dict]:
        return list(self._samples)
