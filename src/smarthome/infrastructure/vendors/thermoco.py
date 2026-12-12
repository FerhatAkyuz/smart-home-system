"""'ThermoCo' termostat entegrasyonu — Object Adapter.

ThermoCo bulut API'si:

* Sıcaklıkları **Fahrenheit** cinsinden kullanır,
* Modları büyük harfli sabitlerle ifade eder (``HEAT``, ``COOL`` ...),
* Ortam sıcaklığını ``read_ambient_f()`` ile döndürür.

``ThermoCoThermostatAdapter`` bizim Celsius tabanlı ``Thermostat``
arayüzümüzü bu API'ye uyarlar.
"""

from __future__ import annotations

from typing import Any

from smarthome.domain.devices.actuators import Thermostat


def c_to_f(c: float) -> float:
    return round(c * 9 / 5 + 32, 1)


def f_to_c(f: float) -> float:
    return round((f - 32) * 5 / 9, 1)


class ThermoCoCloudClient:
    MODE_MAP = {"off": "OFF", "heat": "HEAT", "cool": "COOL", "auto": "AUTO", "eco": "ECO"}

    def __init__(self, device_key: str) -> None:
        self.device_key = device_key
        self.setpoint_f = 69.8
        self.mode = "AUTO"
        self.ambient_f = 68.0
        self.calls: list[tuple[str, Any]] = []

    def put_setpoint(self, fahrenheit: float) -> None:
        self.calls.append(("put_setpoint", fahrenheit))
        self.setpoint_f = fahrenheit

    def put_mode(self, mode: str) -> None:
        if mode not in self.MODE_MAP.values():
            raise ValueError(mode)
        self.calls.append(("put_mode", mode))
        self.mode = mode

    def read_ambient_f(self) -> float:
        return self.ambient_f


class ThermoCoThermostatAdapter(Thermostat):
    def __init__(self, *args: Any, client: ThermoCoCloudClient | None = None, **kwargs: Any) -> None:
        kwargs.setdefault("vendor", "thermoco")
        super().__init__(*args, **kwargs)
        self.client = client or ThermoCoCloudClient(device_key=self.id)
        self.client.put_setpoint(c_to_f(self._state["target_temperature"]))
        self.client.put_mode(ThermoCoCloudClient.MODE_MAP[self._state["mode"]])

    def _after_change_hook(self, attribute: str, old: Any, new: Any) -> None:
        if attribute == "target_temperature":
            self.client.put_setpoint(c_to_f(new))
        elif attribute == "mode":
            self.client.put_mode(ThermoCoCloudClient.MODE_MAP[new])
        super()._after_change_hook(attribute, old, new)

    def refresh_from_cloud(self) -> None:
        """Buluttaki ortam sıcaklığını (°F) okuyup Celsius'a çevirerek günceller."""
        self.update_current_temperature(f_to_c(self.client.read_ambient_f()))
