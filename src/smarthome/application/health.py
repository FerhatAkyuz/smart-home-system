"""Cihaz sağlık izleyicisi (watchdog).

v1.1'e kadar bir sensörün pili bitip sustuğunda sistem bunu fark
etmiyordu: hareket sensörü ölü olsa bile alarm "kurulu" görünüyordu.
Bu servis:

* Her cihazın **son görülme** zamanını tutar (domain olaylarını dinleyerek,
  Observer); durum değişikliği, sensör raporu ve ``DeviceHeartbeat`` sayılır.
* ``sensor_timeout_seconds`` boyunca sessiz kalan sensörü **çevrimdışı**
  işaretler ve ``DeviceHealthWarning`` yayınlar. Sensör yeniden veri
  gönderdiğinde otomatik olarak çevrimiçi olur.
* Pilli cihazlarda düşük (%20) ve kritik (%5) pil uyarısı verir; aynı
  uyarı, pil eşiğin 5 puan üstüne çıkana kadar tekrarlanmaz (histerezis).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from smarthome.application.devices import DeviceService
from smarthome.application.event_bus import EventBus
from smarthome.domain.devices.base import Device, Sensor
from smarthome.domain.events import DeviceHealthWarning, DomainEvent
from smarthome.domain.exceptions import SmartHomeError

TRACKED_TOPICS = ("device.state_changed", "sensor.reported", "device.heartbeat", "device.registered")


class DeviceHealthMonitor:
    def __init__(
        self,
        devices: DeviceService,
        bus: EventBus,
        clock: Callable[[], datetime] = datetime.now,
        sensor_timeout_seconds: int = 180,
        battery_low: int = 20,
        battery_critical: int = 5,
    ) -> None:
        self._devices = devices
        self._bus = bus
        self._clock = clock
        self.sensor_timeout_seconds = sensor_timeout_seconds
        self.battery_low = battery_low
        self.battery_critical = battery_critical
        started = clock()
        self._last_seen: dict[str, datetime] = {d.id: started for d in devices.list()}
        self._battery_alerted: dict[str, str] = {}
        for topic in TRACKED_TOPICS:
            bus.subscribe(topic, self._on_activity)
        bus.subscribe("device.removed", self._on_removed)

    # ------------------------------------------------------------ olaylar
    def _on_activity(self, event: DomainEvent) -> None:
        device_id = getattr(event, "device_id", None)
        if device_id:
            self._last_seen[device_id] = self._clock()

    def _on_removed(self, event: DomainEvent) -> None:
        device_id = getattr(event, "device_id", "")
        self._last_seen.pop(device_id, None)
        self._battery_alerted.pop(device_id, None)

    # ------------------------------------------------------------ denetim
    def tick(self) -> list[DeviceHealthWarning]:
        now = self._clock()
        warnings: list[DeviceHealthWarning] = []
        for device in self._devices.list():
            self._last_seen.setdefault(device.id, now)
            silent = self._silent_for(device, now)
            if isinstance(device, Sensor) and device.online and silent > self.sensor_timeout_seconds:
                try:
                    self._devices.set_online(device.id, False)
                except SmartHomeError:  # pragma: no cover - cihaz bu arada silindiyse
                    continue
                warnings.append(
                    self._warn(
                        device,
                        "silent",
                        f"{device.name} {self.sensor_timeout_seconds} sn'dir sessiz; "
                        "çevrimdışı işaretlendi (pil veya bağlantı?)",
                    )
                )
            warnings += self._check_battery(device)
        return warnings

    def _check_battery(self, device: Device) -> list[DeviceHealthWarning]:
        if "battery" not in device.ATTRIBUTES:
            return []
        level = device.get("battery")
        previous = self._battery_alerted.get(device.id)
        if level <= self.battery_critical and previous != "battery_critical":
            self._battery_alerted[device.id] = "battery_critical"
            return [self._warn(device, "battery_critical", f"{device.name} pili kritik: %{level}", "critical")]
        if self.battery_critical < level <= self.battery_low and previous is None:
            self._battery_alerted[device.id] = "battery_low"
            return [self._warn(device, "battery_low", f"{device.name} pili azaldı: %{level}")]
        if level > self.battery_low + 5 and previous is not None:
            del self._battery_alerted[device.id]  # pil değişti → uyarı yeniden kurulur
        return []

    def _warn(self, device: Device, kind: str, message: str, severity: str = "warning") -> DeviceHealthWarning:
        event = DeviceHealthWarning(device_id=device.id, kind=kind, message=message, severity=severity)
        self._bus.publish(event)
        return event

    def _silent_for(self, device: Device, now: datetime) -> float:
        return (now - self._last_seen.get(device.id, now)).total_seconds()

    # ------------------------------------------------------------ rapor
    def report(self) -> list[dict]:
        now = self._clock()
        rows = []
        for d in self._devices.list():
            silent = int(self._silent_for(d, now))
            battery = d.get("battery") if "battery" in d.ATTRIBUTES else None
            if not d.online:
                status = "offline"
            elif (battery is not None and battery <= self.battery_low) or (
                isinstance(d, Sensor) and silent > self.sensor_timeout_seconds // 2
            ):
                status = "warning"
            else:
                status = "ok"
            rows.append(
                {
                    "id": d.id,
                    "name": d.name,
                    "type": d.type.value,
                    "online": d.online,
                    "last_seen": self._last_seen.get(d.id, now).isoformat(timespec="seconds"),
                    "seconds_since_seen": silent,
                    "battery": battery,
                    "status": status,
                }
            )
        order = {"offline": 0, "warning": 1, "ok": 2}
        return sorted(rows, key=lambda r: (order[r["status"]], r["id"]))

    def summary(self) -> dict[str, int]:
        counts = {"ok": 0, "warning": 0, "offline": 0}
        for row in self.report():
            counts[row["status"]] += 1
        return counts
