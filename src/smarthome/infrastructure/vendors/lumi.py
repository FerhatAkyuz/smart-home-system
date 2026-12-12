"""'Lumi' marka akıllı ampul entegrasyonu — Object Adapter.

Lumi'nin SDK'sı bizim ``Light`` arayüzümüzle **uyumsuzdur**:

* Açma/kapama ``send({"cmd": "switch", "on": 1})`` ile yapılır,
* Parlaklık 0–254 aralığında ("luminance") ifade edilir,
* Renk RGB demeti (tuple) olarak gönderilir.

``LumiLightAdapter`` bir ``Light``'tır (istemci farkı görmez) ve içinde bir
``LumiBulbSDK`` örneği barındırır; her durum değişikliğini SDK'nın
anlayacağı dile çevirir.
"""

from __future__ import annotations

from typing import Any

from smarthome.domain.devices.actuators import Light


class LumiBulbSDK:
    """Satıcının (değiştiremediğimiz) SDK'sını simüle eder."""

    MAX_LUMINANCE = 254

    def __init__(self, serial: str) -> None:
        self.serial = serial
        self.on = 0
        self.luminance = self.MAX_LUMINANCE
        self.rgb: tuple[int, int, int] = (255, 255, 255)
        self.sent: list[dict] = []

    def send(self, payload: dict) -> dict:
        self.sent.append(payload)
        cmd = payload["cmd"]
        if cmd == "switch":
            self.on = int(payload["on"])
        elif cmd == "luminance":
            self.luminance = max(0, min(self.MAX_LUMINANCE, int(payload["level"])))
        elif cmd == "rgb":
            r, g, b = payload["rgb"]
            self.rgb = (int(r), int(g), int(b))
        else:  # pragma: no cover
            raise ValueError(f"unknown cmd {cmd}")
        return {"ok": True, "serial": self.serial}


class LumiLightAdapter(Light):
    def __init__(self, *args: Any, sdk: LumiBulbSDK | None = None, **kwargs: Any) -> None:
        kwargs.setdefault("vendor", "lumi")
        super().__init__(*args, **kwargs)
        self.sdk = sdk or LumiBulbSDK(serial=self.id)
        self._sync_all()

    @staticmethod
    def to_luminance(brightness: int) -> int:
        return round(brightness / 100 * LumiBulbSDK.MAX_LUMINANCE)

    @staticmethod
    def to_rgb(hex_color: str) -> tuple[int, int, int]:
        h = hex_color.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    def _sync_all(self) -> None:
        self.sdk.send({"cmd": "switch", "on": int(self._state["power"])})
        self.sdk.send({"cmd": "luminance", "level": self.to_luminance(self._state["brightness"])})
        self.sdk.send({"cmd": "rgb", "rgb": list(self.to_rgb(self._state["color"]))})

    def _after_change_hook(self, attribute: str, old: Any, new: Any) -> None:
        if attribute == "power":
            self.sdk.send({"cmd": "switch", "on": int(new)})
        elif attribute == "brightness":
            self.sdk.send({"cmd": "luminance", "level": self.to_luminance(new)})
        elif attribute == "color":
            self.sdk.send({"cmd": "rgb", "rgb": list(self.to_rgb(new))})
        super()._after_change_hook(attribute, old, new)
