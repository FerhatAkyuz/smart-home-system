"""Örnek eklenti: hava temizleyici.

Çekirdek kodda tek satır değiştirmeden yeni bir cihaz türü ekler:

* ``AirKind`` — çekirdeğin açık uçlu ``DeviceKind`` tabanından türeyen tür,
* ``AirPurifier`` — fan kademesine göre güç çeken, PM2.5 ölçen, filtre ömrü
  azalan bir cihaz,
* ``register`` — uygulamanın eklenti yükleyicisinin çağırdığı giriş noktası.

Kurulum: ``pip install -e examples/plugins/smarthome-air-purifier``
Kurmadan deneme: ``SMARTHOME_PLUGINS=smarthome_air_purifier:register``
(paket dizini PYTHONPATH'te olmalı).
"""

from __future__ import annotations

from typing import Any, ClassVar

from smarthome.domain.devices.base import AttributeSpec, Capability, Device, DeviceKind

__version__ = "0.1.0"

#: Eklenti API sözleşmesi — uygulama farklı bir sürüm görürse eklentiyi yüklemez.
SMARTHOME_PLUGIN_API = 1


class AirKind(DeviceKind):
    AIR_PURIFIER = "air_purifier"


class AirPurifier(Device):
    TYPE: ClassVar[DeviceKind] = AirKind.AIR_PURIFIER
    CAPABILITIES = frozenset({Capability.SWITCHABLE})
    ATTRIBUTES: ClassVar[dict[str, AttributeSpec]] = {
        "power": AttributeSpec(bool, default=False),
        "fan_speed": AttributeSpec(int, minimum=1, maximum=3, default=1),
        "pm25": AttributeSpec(float, minimum=0, maximum=1000, default=12.0, writable=False),
        "filter_life": AttributeSpec(int, minimum=0, maximum=100, default=100, writable=False),
    }
    WATTS_BY_SPEED: ClassVar[dict[int, float]] = {1: 8.0, 2: 18.0, 3: 35.0}

    def power_consumption_watts(self) -> float:
        if not self._state["power"]:
            return 0.5  # bekleme
        return self.WATTS_BY_SPEED[self._state["fan_speed"]]

    def run_for(self, hours: float) -> None:
        """Filtre ömrünü çalışma süresine göre azaltır (her 50 saatte %1)."""
        if self._state["power"]:
            self._state["filter_life"] = max(0, int(self._state["filter_life"] - hours / 50))


def register(registrar: Any) -> None:
    registrar.register_device_type(AirPurifier)
