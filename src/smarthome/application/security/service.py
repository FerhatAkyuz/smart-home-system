"""Güvenlik sistemi ile sensör olaylarını bağlayan servis.

``SensorReported`` olaylarını dinler (Observer) ve güvenlik durum
makinesine iletir. Durum makinesinin ürettiği olayları tekrar EventBus'a
yayınlar.
"""

from __future__ import annotations

from smarthome.application.event_bus import EventBus
from smarthome.domain.events import DomainEvent, SensorReported
from smarthome.domain.exceptions import InvalidValueError
from smarthome.domain.security import SecuritySystem

WATCHED_SENSORS = {
    "motion_sensor": "motion",
    "contact_sensor": "open",
    "smoke_detector": "smoke",
}


class SecurityService:
    def __init__(self, system: SecuritySystem, bus: EventBus) -> None:
        self._system = system
        self._bus = bus
        bus.subscribe(SensorReported.TOPIC, self._on_sensor)

    @property
    def system(self) -> SecuritySystem:
        return self._system

    def status(self) -> dict:
        return self._system.to_dict()

    def arm(self, mode: str, pin: str) -> dict:
        try:
            if mode == "home":
                self._system.arm_home(pin)
            elif mode == "away":
                self._system.arm_away(pin)
            else:
                raise InvalidValueError("Mod 'home' veya 'away' olmalı")
        finally:
            self._flush()
        return self.status()

    def disarm(self, pin: str) -> dict:
        try:
            self._system.disarm(pin)
        finally:
            self._flush()
        return self.status()

    def change_pin(self, old_pin: str, new_pin: str) -> None:
        try:
            self._system.change_pin(old_pin, new_pin)
        finally:
            self._flush()

    def tick(self) -> None:
        """Gecikmeli durumların (ARMING / PENDING) süresini kontrol eder."""
        self._system.tick()
        self._flush()

    def reset_lockout(self) -> dict:
        self._system.admin_reset_lockout()
        return self.status()

    def _on_sensor(self, event: DomainEvent) -> None:
        if not isinstance(event, SensorReported):
            return
        attribute = WATCHED_SENSORS.get(event.device_type)
        if attribute is None or event.attribute != attribute:
            return
        self._system.handle_sensor(event.device_type, bool(event.value), event.device_id)
        self._flush()

    def flush(self) -> None:
        """Durum makinesinin biriktirdiği olayları yayınlar (dış aktörler için)."""
        self._flush()

    def _flush(self) -> None:
        self._bus.publish_all(self._system.pull_events())
