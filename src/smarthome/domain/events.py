"""Domain olayları (Domain Events).

Domain nesneleri bir şey olduğunda olay *kaydeder*; uygulama katmanı bu
olayları ``EventBus`` üzerinden yayınlar. Böylece domain, kimin dinlediğini
bilmek zorunda kalmaz (gevşek bağlılık).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class DomainEvent:
    """Tüm olayların temel sınıfı. ``TOPIC`` abonelik anahtarıdır."""

    TOPIC: ClassVar[str] = "event"
    #: Yüksek frekanslı "nabız" olayları geçmişe ve WebSocket'e yazılmaz.
    NOISE: ClassVar[bool] = False

    event_id: str = field(default_factory=lambda: uuid.uuid4().hex, kw_only=True)
    occurred_at: datetime = field(default_factory=_now, kw_only=True)

    @property
    def topic(self) -> str:
        return self.TOPIC

    def to_dict(self) -> dict[str, Any]:
        data = dict(self.__dict__.items())
        data["occurred_at"] = self.occurred_at.isoformat()
        data["topic"] = self.topic
        return data


@dataclass(frozen=True)
class DeviceStateChanged(DomainEvent):
    TOPIC: ClassVar[str] = "device.state_changed"

    device_id: str
    device_type: str
    room_id: str | None
    attribute: str
    old_value: Any
    new_value: Any


@dataclass(frozen=True)
class SensorReported(DomainEvent):
    TOPIC: ClassVar[str] = "sensor.reported"

    device_id: str
    device_type: str
    room_id: str | None
    attribute: str
    value: Any


@dataclass(frozen=True)
class DeviceConnectivityChanged(DomainEvent):
    TOPIC: ClassVar[str] = "device.connectivity_changed"

    device_id: str
    online: bool


@dataclass(frozen=True)
class DeviceRegistered(DomainEvent):
    TOPIC: ClassVar[str] = "device.registered"

    device_id: str
    device_type: str
    room_id: str | None


@dataclass(frozen=True)
class DeviceRemoved(DomainEvent):
    TOPIC: ClassVar[str] = "device.removed"

    device_id: str


@dataclass(frozen=True)
class SecurityModeChanged(DomainEvent):
    TOPIC: ClassVar[str] = "security.mode_changed"

    old_mode: str
    new_mode: str


@dataclass(frozen=True)
class AlarmTriggered(DomainEvent):
    TOPIC: ClassVar[str] = "security.alarm_triggered"

    reason: str
    device_id: str | None = None
    severity: str = "critical"


@dataclass(frozen=True)
class SceneActivated(DomainEvent):
    TOPIC: ClassVar[str] = "scene.activated"

    scene_id: str
    scene_name: str


@dataclass(frozen=True)
class RuleFired(DomainEvent):
    TOPIC: ClassVar[str] = "automation.rule_fired"

    rule_id: str
    rule_name: str
    trigger_event_id: str


@dataclass(frozen=True)
class ClockTicked(DomainEvent):
    """Zamanlayıcı tarafından her dakika yayınlanır (zaman tetikli kurallar için)."""

    TOPIC: ClassVar[str] = "clock.ticked"
    NOISE: ClassVar[bool] = True

    hhmm: str
    weekday: int
    date: str = ""
    #: Gün doğumu/batımına göre dakika (negatif = önce); konum yoksa None
    minutes_from_sunrise: int | None = None
    minutes_from_sunset: int | None = None


@dataclass(frozen=True)
class EnergyModeChanged(DomainEvent):
    TOPIC: ClassVar[str] = "energy.mode_changed"

    old_mode: str
    new_mode: str


@dataclass(frozen=True)
class DeviceHeartbeat(DomainEvent):
    """Cihaz durum değiştirmeden "hayattayım" der (ağ geçidi / simülatör)."""

    TOPIC: ClassVar[str] = "device.heartbeat"
    NOISE: ClassVar[bool] = True

    device_id: str


@dataclass(frozen=True)
class DeviceHealthWarning(DomainEvent):
    """Sağlık izleyicisinin uyarısı: sessiz kalan cihaz, düşük pil..."""

    TOPIC: ClassVar[str] = "device.health_warning"

    device_id: str
    kind: str  # "silent" | "battery_low" | "battery_critical"
    message: str
    severity: str = "warning"


@dataclass(frozen=True)
class EnergyBudgetAlert(DomainEvent):
    """Aylık enerji bütçesi uyarı eşiğine ulaştı ya da aşıldı."""

    TOPIC: ClassVar[str] = "energy.budget_alert"

    level: str  # "warning" | "exceeded"
    month: str
    spent: float
    budget: float
    projected: float | None = None
    switched_to_eco: bool = False


@dataclass(frozen=True)
class PresenceChanged(DomainEvent):
    """Bir hane üyesi eve geldi (home=True) ya da evden ayrıldı."""

    TOPIC: ClassVar[str] = "presence.changed"

    user_id: str
    name: str
    home: bool
    source: str = "manual"


@dataclass(frozen=True)
class HomeOccupancyChanged(DomainEvent):
    """Ev tamamen boşaldı (occupied=False) ya da ilk kişi geldi."""

    TOPIC: ClassVar[str] = "presence.occupancy_changed"

    occupied: bool
    residents_home: int
    last_user_id: str | None = None


@dataclass(frozen=True)
class BackupRestored(DomainEvent):
    TOPIC: ClassVar[str] = "system.backup_restored"

    rooms: int
    devices: int
    scenes: int
    rules: int
