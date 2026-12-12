"""Bildirim kanalı adaptörleri.

Gerçek bir sistemde bunlar FCM (push), SMTP (e-posta) ve bir SMS
sağlayıcısına bağlanır. Proje kapsamında, gönderimleri loglayan ve
``outbox`` listesinde tutan simüle adaptörler kullanılır. Gerçek
entegrasyona geçmek için yalnızca bu sınıfların değiştirilmesi yeterlidir
(Ports & Adapters).
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime

from smarthome.application.ports import NotificationChannel

logger = logging.getLogger("smarthome.notifications")


class SimulatedChannel(NotificationChannel):
    def __init__(self, name: str, recipient: str) -> None:
        self.name = name
        self.recipient = recipient
        self.outbox: deque[dict] = deque(maxlen=100)

    def send(self, title: str, message: str, severity: str) -> None:
        entry = {
            "to": self.recipient,
            "title": title,
            "message": message,
            "severity": severity,
            "at": datetime.now().isoformat(timespec="seconds"),
        }
        self.outbox.appendleft(entry)
        logger.info("[%s → %s] %s: %s", self.name.upper(), self.recipient, title, message)


def push_channel() -> SimulatedChannel:
    return SimulatedChannel("push", "mobil-uygulama")


def email_channel() -> SimulatedChannel:
    return SimulatedChannel("email", "ev-sahibi@example.com")


def sms_channel() -> SimulatedChannel:
    return SimulatedChannel("sms", "+90 5xx xxx xx xx")
