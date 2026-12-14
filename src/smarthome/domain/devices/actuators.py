"""Eyleyici (actuator) cihazlar: ışık, termostat, kilit, priz, kamera, panjur."""

from __future__ import annotations

import re
from typing import Any

from smarthome.domain.devices.base import (
    AttributeSpec,
    Capability,
    Device,
    DeviceType,
    SwitchableMixin,
)
from smarthome.domain.exceptions import InvalidValueError

_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class Light(SwitchableMixin, Device):
    TYPE = DeviceType.LIGHT
    CAPABILITIES = frozenset({Capability.SWITCHABLE, Capability.DIMMABLE, Capability.COLOR})
    ATTRIBUTES = {
        "power": AttributeSpec(bool, default=False),
        "brightness": AttributeSpec(int, minimum=0, maximum=100, default=100),
        "color": AttributeSpec(str, default="#FFFFFF"),
    }
    RATED_WATTS = 9.0

    def _validate_hook(self, attribute: str, value: Any) -> None:
        if attribute == "color" and not _HEX_COLOR.match(value):
            raise InvalidValueError("Renk #RRGGBB formatında olmalı")

    DEFAULT_ON_BRIGHTNESS = 100

    def _after_change_hook(self, attribute: str, old: Any, new: Any) -> None:
        # Parlaklık 0'a çekilirse ışık kapanır; >0 ise açılır (doğal davranış).
        if attribute == "brightness":
            if new == 0 and self._state["power"]:
                self._write("power", False)
            elif new > 0 and not self._state["power"]:
                self._write("power", True)
        # v1.2 (Hypothesis'in bulduğu hata): %0 parlaklıktaki lamba açılınca "açık ama
        # karanlık" kalıyordu. Değişmez: açık lamba ⇒ parlaklık > 0.
        elif attribute == "power" and new and self._state["brightness"] == 0:
            self._write("brightness", self.DEFAULT_ON_BRIGHTNESS)

    def power_consumption_watts(self) -> float:
        if not self.online:
            return 0.0
        if not self._state["power"]:
            return 0.3
        return round(self.RATED_WATTS * self._state["brightness"] / 100, 2)


class Thermostat(Device):
    TYPE = DeviceType.THERMOSTAT
    CAPABILITIES = frozenset({Capability.CLIMATE, Capability.POWER_METERING})
    MODES = ("off", "heat", "cool", "auto", "eco")
    ATTRIBUTES = {
        "mode": AttributeSpec(str, choices=MODES, default="auto"),
        "target_temperature": AttributeSpec(float, minimum=5, maximum=35, default=21.0),
        "current_temperature": AttributeSpec(float, writable=False, default=20.0),
    }

    HYSTERESIS = 0.5  # °C — gerçek termostatlardaki "ölü bant"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._direction = 0  # +1 ısıtıyor, -1 soğutuyor, 0 boşta
        self._recompute_activity()

    def update_current_temperature(self, value: float) -> None:
        """Ortam sıcaklığı sensörden gelir; kullanıcı tarafından yazılamaz."""
        spec = self.ATTRIBUTES["current_temperature"]
        self._write("current_temperature", spec.coerce("current_temperature", value))

    def _after_change_hook(self, attribute: str, old: Any, new: Any) -> None:
        if attribute == "mode":
            self._direction = 0
        self._recompute_activity()

    def _recompute_activity(self) -> None:
        """Histerezisli kontrol: hedeften 0.5°C saptığında çalışır, hedefe ulaşınca durur.

        Bu sayede cihaz hedef sıcaklık etrafında sürekli aç/kapa yapmaz.
        """
        mode = self._state["mode"]
        diff = self._state["target_temperature"] - self._state["current_temperature"]
        if mode == "off":
            self._direction = 0
            return
        can_heat = mode in ("heat", "auto", "eco")
        can_cool = mode in ("cool", "auto", "eco")
        if (self._direction > 0 and (diff <= 0 or not can_heat)) or (
            self._direction < 0 and (diff >= 0 or not can_cool)
        ):
            self._direction = 0
        if self._direction == 0:
            if can_heat and diff > self.HYSTERESIS:
                self._direction = 1
            elif can_cool and diff < -self.HYSTERESIS:
                self._direction = -1

    @property
    def is_active(self) -> bool:
        return self._direction != 0

    @property
    def hvac_action(self) -> str:
        return {1: "heating", -1: "cooling", 0: "idle"}[self._direction]

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["hvac_action"] = self.hvac_action
        return data

    def power_consumption_watts(self) -> float:
        if not self.online:
            return 0.0
        if self._state["mode"] == "off":
            return 1.0
        base = 1500.0 if self.is_active else 15.0
        return base * 0.6 if self._state["mode"] == "eco" and self.is_active else base


class DoorLock(Device):
    TYPE = DeviceType.DOOR_LOCK
    CAPABILITIES = frozenset({Capability.LOCKABLE})
    ATTRIBUTES = {
        "locked": AttributeSpec(bool, default=True),
        "battery": AttributeSpec(int, writable=False, minimum=0, maximum=100, default=100),
    }

    def lock(self) -> Any:
        return self.set_attribute("locked", True)

    def unlock(self) -> Any:
        return self.set_attribute("locked", False)

    def _validate_hook(self, attribute: str, value: Any) -> None:
        if attribute == "locked" and self._state["battery"] <= 0:
            raise InvalidValueError("Kilidin pili bitmiş; mekanik anahtar kullanın")

    def update_battery(self, level: int) -> None:
        spec = self.ATTRIBUTES["battery"]
        self._write("battery", spec.coerce("battery", level))

    def power_consumption_watts(self) -> float:
        return 0.2 if self.online else 0.0


class SmartPlug(SwitchableMixin, Device):
    TYPE = DeviceType.SMART_PLUG
    CAPABILITIES = frozenset({Capability.SWITCHABLE, Capability.POWER_METERING})
    ATTRIBUTES = {
        "power": AttributeSpec(bool, default=False),
        "load_watts": AttributeSpec(float, writable=False, minimum=0, maximum=3680, default=0.0),
    }

    def update_load(self, watts: float) -> None:
        spec = self.ATTRIBUTES["load_watts"]
        self._write("load_watts", spec.coerce("load_watts", watts))

    def power_consumption_watts(self) -> float:
        if not self.online:
            return 0.0
        return round(self._state["load_watts"], 2) if self._state["power"] else 0.4


class Camera(SwitchableMixin, Device):
    TYPE = DeviceType.CAMERA
    CAPABILITIES = frozenset({Capability.SWITCHABLE, Capability.RECORDING})
    ATTRIBUTES = {
        "power": AttributeSpec(bool, default=True),
        "recording": AttributeSpec(bool, default=False),
        "resolution": AttributeSpec(str, choices=("720p", "1080p", "4k"), default="1080p"),
    }

    def _validate_hook(self, attribute: str, value: Any) -> None:
        if attribute == "recording" and value and not self._state["power"]:
            raise InvalidValueError("Kapalı kamera kayıt yapamaz")

    def _after_change_hook(self, attribute: str, old: Any, new: Any) -> None:
        if attribute == "power" and not new and self._state["recording"]:
            self._write("recording", False)

    def power_consumption_watts(self) -> float:
        if not self.online or not self._state["power"]:
            return 0.0
        return 6.5 if self._state["recording"] else 4.0


class Blinds(Device):
    TYPE = DeviceType.BLINDS
    CAPABILITIES = frozenset({Capability.POSITIONABLE})
    ATTRIBUTES = {
        "position": AttributeSpec(int, minimum=0, maximum=100, default=0),  # 0=kapalı 100=açık
    }

    def open(self) -> Any:
        return self.set_attribute("position", 100)

    def close(self) -> Any:
        return self.set_attribute("position", 0)
