"""Bildirim zinciri — Chain of Responsibility deseni.

Bir bildirim zincirin başından girer ve her halka şunlardan birini yapar:
işler ve iletir, yalnızca iletir ya da **zinciri durdurur**.

Varsayılan zincir::

    Inbox (hepsi) → QuietHours (gece INFO'ları durdur) →
    Push (WARNING+) → E-posta (WARNING+) → SMS (yalnızca CRITICAL)

Böylece "duman alarmı" SMS'e kadar ulaşırken "lamba çevrimdışı" yalnızca
uygulama içi kutuya düşer. Zincirin sırası ve halkaları çalışma zamanında
değiştirilebilir; gönderen taraf alıcıları tanımaz.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time
from enum import IntEnum

from smarthome.application.event_bus import EventBus
from smarthome.application.ports import NotificationChannel
from smarthome.domain.events import (
    AlarmTriggered,
    DeviceConnectivityChanged,
    DeviceHealthWarning,
    DomainEvent,
    SecurityModeChanged,
)


class Severity(IntEnum):
    INFO = 10
    WARNING = 20
    CRITICAL = 30

    @classmethod
    def parse(cls, value: str | int | Severity) -> Severity:
        if isinstance(value, Severity):
            return value
        if isinstance(value, int):
            return cls(value)
        return cls[str(value).upper()]


@dataclass
class Notification:
    title: str
    message: str
    severity: Severity = Severity.INFO
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created_at: datetime = field(default_factory=datetime.now)
    delivered_via: list[str] = field(default_factory=list)
    read: bool = False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "message": self.message,
            "severity": self.severity.name.lower(),
            "created_at": self.created_at.isoformat(timespec="seconds"),
            "delivered_via": list(self.delivered_via),
            "read": self.read,
        }


class NotificationHandler(ABC):
    def __init__(self) -> None:
        self._next: NotificationHandler | None = None

    def set_next(self, handler: NotificationHandler) -> NotificationHandler:
        self._next = handler
        return handler  # zincirleme kurulum için: a.set_next(b).set_next(c)

    def handle(self, notification: Notification) -> None:
        if self.process(notification) and self._next is not None:
            self._next.handle(notification)

    @abstractmethod
    def process(self, notification: Notification) -> bool:
        """İşle; zincirin devam etmesi için True döndür."""

    def chain_names(self) -> list[str]:
        names: list[str] = []
        node: NotificationHandler | None = self
        while node is not None:
            names.append(
                type(node).__name__ if not isinstance(node, ChannelHandler) else f"Channel({node.channel.name})"
            )
            node = node._next
        return names


class InboxHandler(NotificationHandler):
    """Tüm bildirimleri uygulama içi gelen kutusuna yazar."""

    def __init__(self, capacity: int = 200) -> None:
        super().__init__()
        self.items: deque[Notification] = deque(maxlen=capacity)

    def process(self, notification: Notification) -> bool:
        self.items.appendleft(notification)
        notification.delivered_via.append("inbox")
        return True


class QuietHoursFilter(NotificationHandler):
    """Sessiz saatlerde eşiğin altındaki bildirimlerin dış kanallara gitmesini engeller."""

    def __init__(
        self,
        start: str = "23:00",
        end: str = "07:00",
        threshold: Severity = Severity.WARNING,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        super().__init__()
        self.start, self.end = time.fromisoformat(start), time.fromisoformat(end)
        self.threshold = threshold
        self._clock = clock

    def _quiet_now(self) -> bool:
        now = self._clock().time()
        if self.start <= self.end:
            return self.start <= now < self.end
        return now >= self.start or now < self.end

    def process(self, notification: Notification) -> bool:
        return not (self._quiet_now() and notification.severity < self.threshold)


class ChannelHandler(NotificationHandler):
    """Belirli bir önem seviyesi ve üzerini bir kanala (port) iletir."""

    def __init__(self, channel: NotificationChannel, min_severity: Severity) -> None:
        super().__init__()
        self.channel = channel
        self.min_severity = min_severity

    def process(self, notification: Notification) -> bool:
        if notification.severity >= self.min_severity:
            self.channel.send(notification.title, notification.message, notification.severity.name)
            notification.delivered_via.append(self.channel.name)
        return True


def build_default_chain(
    inbox: InboxHandler,
    push: NotificationChannel,
    email: NotificationChannel,
    sms: NotificationChannel,
    quiet: QuietHoursFilter | None = None,
) -> NotificationHandler:
    quiet = quiet or QuietHoursFilter()
    inbox.set_next(quiet).set_next(ChannelHandler(push, Severity.WARNING)).set_next(
        ChannelHandler(email, Severity.WARNING)
    ).set_next(ChannelHandler(sms, Severity.CRITICAL))
    return inbox


class NotificationService:
    """Domain olaylarını bildirime çevirir ve zincire sokar (Observer + CoR)."""

    def __init__(self, chain: NotificationHandler, inbox: InboxHandler, bus: EventBus) -> None:
        self._chain = chain
        self._inbox = inbox
        bus.subscribe(AlarmTriggered.TOPIC, self._on_alarm)
        bus.subscribe(DeviceConnectivityChanged.TOPIC, self._on_connectivity)
        bus.subscribe(SecurityModeChanged.TOPIC, self._on_security_mode)
        bus.subscribe(DeviceHealthWarning.TOPIC, self._on_health)

    def notify(self, title: str, message: str, severity: Severity | str = Severity.INFO) -> Notification:
        n = Notification(title=title, message=message, severity=Severity.parse(severity))
        self._chain.handle(n)
        return n

    def inbox(self, limit: int = 50, unread_only: bool = False) -> list[dict]:
        items = [n for n in self._inbox.items if not (unread_only and n.read)]
        return [n.to_dict() for n in items[:limit]]

    def mark_all_read(self) -> int:
        count = 0
        for n in self._inbox.items:
            if not n.read:
                n.read, count = True, count + 1
        return count

    def unread_count(self) -> int:
        return sum(1 for n in self._inbox.items if not n.read)

    def chain_description(self) -> list[str]:
        return self._chain.chain_names()

    # ------------------------------------------------------ olay işleyiciler
    def _on_alarm(self, event: DomainEvent) -> None:
        if not isinstance(event, AlarmTriggered):
            return
        self.notify("🚨 ALARM", event.reason, Severity.parse(event.severity))

    def _on_connectivity(self, event: DomainEvent) -> None:
        if not isinstance(event, DeviceConnectivityChanged):
            return
        if not event.online:
            self.notify("Cihaz çevrimdışı", f"{event.device_id} bağlantısı koptu", Severity.WARNING)
        else:
            self.notify("Cihaz çevrimiçi", f"{event.device_id} yeniden bağlandı", Severity.INFO)

    def _on_health(self, event: DomainEvent) -> None:
        if not isinstance(event, DeviceHealthWarning):
            return
        self.notify("🩺 Cihaz sağlığı", event.message, Severity.parse(event.severity))

    def _on_security_mode(self, event: DomainEvent) -> None:
        if not isinstance(event, SecurityModeChanged):
            return
        labels = {
            "disarmed": "devre dışı",
            "armed_home": "kurulu (evde)",
            "armed_away": "kurulu (dışarıda)",
            "arming": "kuruluyor (çıkış süresi başladı)",
            "triggered": "ALARM",
        }
        if event.new_mode == "pending":
            self.notify("⏳ Giriş algılandı", "Alarm çalmadan önce PIN ile devre dışı bırakın", Severity.WARNING)
        elif event.new_mode != "triggered":
            self.notify("Güvenlik modu", f"Alarm sistemi {labels.get(event.new_mode, event.new_mode)}", Severity.INFO)
