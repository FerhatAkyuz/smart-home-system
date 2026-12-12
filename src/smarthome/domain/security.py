"""Alarm/Güvenlik sistemi — State deseni.

Durum diyagramı::

                 arm_home()                    arm_away()
    ┌──────────┐ ─────────► ┌────────────┐   ┌────────────┐
    │ DISARMED │            │ ARMED_HOME │   │ ARMED_AWAY │
    └──────────┘ ◄───────── └────────────┘   └────────────┘
         ▲  ▲      disarm(pin)    │ kapı/pencere     │ hareket veya
         │  │                     ▼ açıldı           ▼ kapı/pencere
         │  │                ┌───────────┐ ◄─────────┘
         │  └─ disarm(pin) ─ │ TRIGGERED │ ◄── duman (her durumda)
         │                   └───────────┘
         └─ disarm(pin) ── (her durumdan)

Her durum, ``SecurityState`` arayüzünü uygulayan ayrı bir sınıftır.
``SecuritySystem`` (context) davranışı mevcut durum nesnesine devreder;
böylece büyük ``if/elif`` blokları yerine polimorfizm kullanılır.
"""

from __future__ import annotations

import hashlib
import hmac
from abc import ABC, abstractmethod
from enum import Enum

from smarthome.domain.events import AlarmTriggered, DomainEvent, SecurityModeChanged
from smarthome.domain.exceptions import (
    InvalidPinError,
    InvalidTransitionError,
    SecurityLockedOutError,
)


class SecurityMode(str, Enum):
    DISARMED = "disarmed"
    ARMED_HOME = "armed_home"
    ARMED_AWAY = "armed_away"
    TRIGGERED = "triggered"


class SecurityState(ABC):
    mode: SecurityMode

    def arm_home(self, ctx: "SecuritySystem") -> None:
        raise InvalidTransitionError(f"{self.mode.value} durumundan ARMED_HOME'a geçilemez")

    def arm_away(self, ctx: "SecuritySystem") -> None:
        raise InvalidTransitionError(f"{self.mode.value} durumundan ARMED_AWAY'e geçilemez")

    def disarm(self, ctx: "SecuritySystem") -> None:
        ctx._transition(DisarmedState())

    @abstractmethod
    def on_sensor(self, ctx: "SecuritySystem", sensor_type: str, active: bool, device_id: str | None) -> None:
        ...

    def _handle_smoke(self, ctx: "SecuritySystem", sensor_type: str, active: bool, device_id: str | None) -> bool:
        if sensor_type == "smoke_detector" and active:
            ctx._trigger("Duman algılandı — yangın riski!", device_id)
            return True
        return False


class DisarmedState(SecurityState):
    mode = SecurityMode.DISARMED

    def arm_home(self, ctx: "SecuritySystem") -> None:
        ctx._transition(ArmedHomeState())

    def arm_away(self, ctx: "SecuritySystem") -> None:
        ctx._transition(ArmedAwayState())

    def disarm(self, ctx: "SecuritySystem") -> None:
        pass  # zaten devre dışı

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        self._handle_smoke(ctx, sensor_type, active, device_id)


class ArmedHomeState(SecurityState):
    """Evdeyken: yalnızca kapı/pencere açılması alarmı tetikler, iç hareket serbest."""

    mode = SecurityMode.ARMED_HOME

    def arm_away(self, ctx: "SecuritySystem") -> None:
        ctx._transition(ArmedAwayState())

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        if self._handle_smoke(ctx, sensor_type, active, device_id):
            return
        if sensor_type == "contact_sensor" and active:
            ctx._trigger("Kurulu (evde) moddayken kapı/pencere açıldı", device_id)


class ArmedAwayState(SecurityState):
    """Dışarıdayken: hareket veya kapı/pencere açılması alarmı tetikler."""

    mode = SecurityMode.ARMED_AWAY

    def arm_home(self, ctx: "SecuritySystem") -> None:
        ctx._transition(ArmedHomeState())

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        if self._handle_smoke(ctx, sensor_type, active, device_id):
            return
        if sensor_type in ("motion_sensor", "contact_sensor") and active:
            ctx._trigger("Kurulu (dışarıda) moddayken izinsiz giriş algılandı", device_id)


class TriggeredState(SecurityState):
    mode = SecurityMode.TRIGGERED

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        pass  # alarm zaten çalıyor


def _hash_pin(pin: str) -> str:
    return hashlib.sha256(f"smarthome::{pin}".encode()).hexdigest()


class SecuritySystem:
    """State deseninin *context* sınıfı."""

    MAX_FAILED_ATTEMPTS = 3

    def __init__(self, pin: str = "1234") -> None:
        self._state: SecurityState = DisarmedState()
        self._pin_hash = _hash_pin(pin)
        self._failed_attempts = 0
        self._locked_out = False
        self._pending_events: list[DomainEvent] = []
        self.last_alarm_reason: str | None = None

    # ---------------------------------------------------------------- sorgular
    @property
    def mode(self) -> SecurityMode:
        return self._state.mode

    @property
    def is_armed(self) -> bool:
        return self.mode in (SecurityMode.ARMED_HOME, SecurityMode.ARMED_AWAY)

    @property
    def locked_out(self) -> bool:
        return self._locked_out

    # ---------------------------------------------------------------- komutlar
    def arm_home(self, pin: str) -> None:
        self._verify(pin)
        self._state.arm_home(self)

    def arm_away(self, pin: str) -> None:
        self._verify(pin)
        self._state.arm_away(self)

    def disarm(self, pin: str) -> None:
        self._verify(pin)
        self.last_alarm_reason = None
        self._state.disarm(self)

    def handle_sensor(self, sensor_type: str, active: bool, device_id: str | None = None) -> None:
        self._state.on_sensor(self, sensor_type, active, device_id)

    def change_pin(self, old_pin: str, new_pin: str) -> None:
        self._verify(old_pin)
        if not (new_pin.isdigit() and 4 <= len(new_pin) <= 8):
            raise InvalidPinError("PIN 4-8 haneli rakamlardan oluşmalı")
        self._pin_hash = _hash_pin(new_pin)

    def admin_reset_lockout(self) -> None:
        self._locked_out = False
        self._failed_attempts = 0

    # --------------------------------------------------------- iç yardımcılar
    def _verify(self, pin: str) -> None:
        if self._locked_out:
            raise SecurityLockedOutError("Çok fazla hatalı deneme. Yönetici kilidi açmalı.")
        if not hmac.compare_digest(_hash_pin(pin), self._pin_hash):
            self._failed_attempts += 1
            if self._failed_attempts >= self.MAX_FAILED_ATTEMPTS:
                self._locked_out = True
                self._record(AlarmTriggered(reason="Art arda hatalı PIN girişi", severity="warning"))
            raise InvalidPinError("Hatalı PIN")
        self._failed_attempts = 0

    def _transition(self, new_state: SecurityState) -> None:
        old = self._state.mode
        self._state = new_state
        if old != new_state.mode:
            self._record(SecurityModeChanged(old_mode=old.value, new_mode=new_state.mode.value))

    def _trigger(self, reason: str, device_id: str | None) -> None:
        self.last_alarm_reason = reason
        self._transition(TriggeredState())
        self._record(AlarmTriggered(reason=reason, device_id=device_id))

    def _record(self, event: DomainEvent) -> None:
        self._pending_events.append(event)

    def pull_events(self) -> list[DomainEvent]:
        events, self._pending_events = self._pending_events, []
        return events

    def to_dict(self) -> dict:
        return {
            "mode": self.mode.value,
            "armed": self.is_armed,
            "locked_out": self._locked_out,
            "last_alarm_reason": self.last_alarm_reason,
        }
