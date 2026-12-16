"""Alarm/Güvenlik sistemi — State deseni.

Gerçek alarm panellerindeki gibi iki gecikme vardır:

* **Çıkış gecikmesi (ARMING):** Alarm kurulduktan sonra evden çıkmak için
  süre tanınır; bu sürede kapı açılması alarm tetiklemez.
* **Giriş gecikmesi (PENDING):** Kurulu sistemde izinsiz giriş algılanınca
  alarm hemen çalmaz; ev sahibine PIN girmesi için süre tanınır. Süre
  dolarsa TRIGGERED olur.

Duman her durumda gecikmesiz alarm tetikler.

Durum diyagramı::

                  arm(pin)            süre doldu
    ┌──────────┐ ─────────► ┌────────┐ ─────────► ┌────────────┐
    │ DISARMED │            │ ARMING │            │ ARMED_HOME │
    │          │ ◄───────── └────────┘            │ ARMED_AWAY │
    └──────────┘  disarm(pin)                     └────────────┘
       ▲  ▲  ▲                                      │ izinsiz giriş
       │  │  │  disarm(pin)   ┌─────────┐ ◄─────────┘
       │  │  └─────────────── │ PENDING │
       │  │                   └─────────┘
       │  │                        │ süre doldu
       │  │   disarm(pin)    ┌───────────┐
       │  └───────────────── │ TRIGGERED │ ◄── duman (her durumda, gecikmesiz)
       │                     └───────────┘

Her durum, ``SecurityState`` arayüzünü uygulayan ayrı bir sınıftır.
``SecuritySystem`` (context) davranışı mevcut durum nesnesine devreder;
zaman ilerlemesi ``tick()`` ile durum nesnesine iletilir.
"""

from __future__ import annotations

import hashlib
import hmac
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import Enum

from smarthome.domain.events import AlarmTriggered, DomainEvent, SecurityModeChanged
from smarthome.domain.exceptions import (
    InvalidPinError,
    InvalidTransitionError,
    SecurityLockedOutError,
)


class SecurityMode(str, Enum):
    DISARMED = "disarmed"
    ARMING = "arming"
    ARMED_HOME = "armed_home"
    ARMED_AWAY = "armed_away"
    PENDING = "pending"
    TRIGGERED = "triggered"


class SecurityState(ABC):
    mode: SecurityMode
    deadline: datetime | None = None

    def arm_home(self, ctx: SecuritySystem) -> None:
        raise InvalidTransitionError(f"{self.mode.value} durumundan ARMED_HOME'a geçilemez")

    def arm_away(self, ctx: SecuritySystem) -> None:
        raise InvalidTransitionError(f"{self.mode.value} durumundan ARMED_AWAY'e geçilemez")

    def disarm(self, ctx: SecuritySystem) -> None:
        ctx._transition(DisarmedState())

    def on_tick(self, ctx: SecuritySystem, now: datetime) -> None:
        """Zamana bağlı durumlar (ARMING, PENDING) bu kancayı ezer."""

    @abstractmethod
    def on_sensor(self, ctx: SecuritySystem, sensor_type: str, active: bool, device_id: str | None) -> None: ...

    def _handle_smoke(self, ctx: SecuritySystem, sensor_type: str, active: bool, device_id: str | None) -> bool:
        if sensor_type == "smoke_detector" and active:
            ctx._trigger("Duman algılandı — yangın riski!", device_id)
            return True
        return False


def _armed_state(target: SecurityMode) -> SecurityState:
    return ArmedHomeState() if target == SecurityMode.ARMED_HOME else ArmedAwayState()


class DisarmedState(SecurityState):
    mode = SecurityMode.DISARMED

    def arm_home(self, ctx: SecuritySystem) -> None:
        ctx._begin_arming(SecurityMode.ARMED_HOME)

    def arm_away(self, ctx: SecuritySystem) -> None:
        ctx._begin_arming(SecurityMode.ARMED_AWAY)

    def disarm(self, ctx: SecuritySystem) -> None:
        pass  # zaten devre dışı

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        self._handle_smoke(ctx, sensor_type, active, device_id)


class ArmingState(SecurityState):
    """Çıkış gecikmesi: evden çıkarken kapı açılması alarm tetiklemez."""

    mode = SecurityMode.ARMING

    def __init__(self, target: SecurityMode, deadline: datetime) -> None:
        self.target = target
        self.deadline = deadline

    def arm_home(self, ctx: SecuritySystem) -> None:
        self.target = SecurityMode.ARMED_HOME  # hedef değişir, süre korunur

    def arm_away(self, ctx: SecuritySystem) -> None:
        self.target = SecurityMode.ARMED_AWAY

    def on_tick(self, ctx: SecuritySystem, now: datetime) -> None:
        if self.deadline is not None and now >= self.deadline:
            ctx._transition(_armed_state(self.target))

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        self._handle_smoke(ctx, sensor_type, active, device_id)


class ArmedHomeState(SecurityState):
    """Evdeyken: yalnızca kapı/pencere açılması alarmı tetikler, iç hareket serbest."""

    mode = SecurityMode.ARMED_HOME

    def arm_away(self, ctx: SecuritySystem) -> None:
        ctx._transition(ArmedAwayState())

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        if self._handle_smoke(ctx, sensor_type, active, device_id):
            return
        if sensor_type == "contact_sensor" and active:
            ctx._intrusion("Kurulu (evde) moddayken kapı/pencere açıldı", device_id)


class ArmedAwayState(SecurityState):
    """Dışarıdayken: hareket veya kapı/pencere açılması alarmı tetikler."""

    mode = SecurityMode.ARMED_AWAY

    def arm_home(self, ctx: SecuritySystem) -> None:
        ctx._transition(ArmedHomeState())

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        if self._handle_smoke(ctx, sensor_type, active, device_id):
            return
        if sensor_type in ("motion_sensor", "contact_sensor") and active:
            ctx._intrusion("Kurulu (dışarıda) moddayken izinsiz giriş algılandı", device_id)


class PendingState(SecurityState):
    """Giriş gecikmesi: PIN girilmezse süre sonunda alarm çalar."""

    mode = SecurityMode.PENDING

    def __init__(self, reason: str, device_id: str | None, deadline: datetime) -> None:
        self.reason = reason
        self.device_id = device_id
        self.deadline = deadline

    def on_tick(self, ctx: SecuritySystem, now: datetime) -> None:
        if self.deadline is not None and now >= self.deadline:
            ctx._trigger(self.reason, self.device_id)

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        self._handle_smoke(ctx, sensor_type, active, device_id)  # yangın beklemez


class TriggeredState(SecurityState):
    mode = SecurityMode.TRIGGERED

    def on_sensor(self, ctx, sensor_type, active, device_id) -> None:
        pass  # alarm zaten çalıyor


def _hash_pin(pin: str) -> str:
    return hashlib.sha256(f"smarthome::{pin}".encode()).hexdigest()


class SecuritySystem:
    """State deseninin *context* sınıfı."""

    MAX_FAILED_ATTEMPTS = 3

    def __init__(
        self,
        pin: str = "1234",
        exit_delay_seconds: int = 0,
        entry_delay_seconds: int = 0,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._state: SecurityState = DisarmedState()
        self._pin_hash = _hash_pin(pin)
        self._failed_attempts = 0
        self._locked_out = False
        self._pending_events: list[DomainEvent] = []
        self.exit_delay_seconds = max(0, exit_delay_seconds)
        self.entry_delay_seconds = max(0, entry_delay_seconds)
        self._clock = clock
        self.last_alarm_reason: str | None = None

    # ---------------------------------------------------------------- sorgular
    @property
    def mode(self) -> SecurityMode:
        return self._state.mode

    @property
    def is_armed(self) -> bool:
        return self.mode in (SecurityMode.ARMED_HOME, SecurityMode.ARMED_AWAY, SecurityMode.PENDING)

    @property
    def locked_out(self) -> bool:
        return self._locked_out

    def seconds_remaining(self) -> int | None:
        deadline = self._state.deadline
        if deadline is None:
            return None
        return max(0, int((deadline - self._clock()).total_seconds() + 0.999))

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

    # ------------------------------------------------ güvenilir sistem aktörü
    def system_arm_away(self) -> bool:
        """PIN'siz kurulum — yalnızca uygulama içi otomasyon (son kişi çıktı) içindir.

        Durum makinesinin kuralları aynen geçerlidir; geçersiz geçişte
        (ör. alarm çalarken) hiçbir şey yapmaz ve ``False`` döner.
        """
        if self.mode != SecurityMode.DISARMED:
            return False
        self._state.arm_away(self)
        return True

    def system_disarm(self) -> bool:
        """PIN'siz devre dışı bırakma — sadece ``ARMING`` veya ``ARMED_AWAY`` iken.

        Alarm çalarken (PENDING/TRIGGERED) veya gece modunda (ARMED_HOME)
        otomasyon alarmı kapatamaz; bu durumlarda insan PIN'i gerekir.
        """
        if self.mode not in (SecurityMode.ARMING, SecurityMode.ARMED_AWAY):
            return False
        if self.mode == SecurityMode.ARMING and getattr(self._state, "target", None) != SecurityMode.ARMED_AWAY:
            return False
        self._state.disarm(self)
        return True

    def handle_sensor(self, sensor_type: str, active: bool, device_id: str | None = None) -> None:
        self._state.on_sensor(self, sensor_type, active, device_id)

    def tick(self) -> None:
        """Zamanı ilerletir; süresi dolan ARMING/PENDING durumları geçiş yapar."""
        self._state.on_tick(self, self._clock())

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

    def _begin_arming(self, target: SecurityMode) -> None:
        if self.exit_delay_seconds == 0:
            self._transition(_armed_state(target))
        else:
            deadline = self._clock() + timedelta(seconds=self.exit_delay_seconds)
            self._transition(ArmingState(target, deadline))

    def _intrusion(self, reason: str, device_id: str | None) -> None:
        if self.entry_delay_seconds == 0:
            self._trigger(reason, device_id)
        else:
            deadline = self._clock() + timedelta(seconds=self.entry_delay_seconds)
            self.last_alarm_reason = reason
            self._transition(PendingState(reason, device_id, deadline))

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
        target = getattr(self._state, "target", None)
        return {
            "mode": self.mode.value,
            "armed": self.is_armed,
            "locked_out": self._locked_out,
            "last_alarm_reason": self.last_alarm_reason,
            "target_mode": target.value if target else None,
            "seconds_remaining": self.seconds_remaining(),
            "exit_delay_seconds": self.exit_delay_seconds,
            "entry_delay_seconds": self.entry_delay_seconds,
        }
