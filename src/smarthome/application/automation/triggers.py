"""Kural tetikleyicileri: hangi olay kuralı değerlendirmeye alır?"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from smarthome.domain.events import ClockTicked, DomainEvent


class Trigger(ABC):
    @abstractmethod
    def matches(self, event: DomainEvent) -> bool: ...

    @property
    @abstractmethod
    def topic(self) -> str:
        """Bu tetikleyicinin dinlediği olay konusu (kural motoru indeksi için)."""

    @abstractmethod
    def to_dict(self) -> dict: ...


@dataclass
class EventTrigger(Trigger):
    """Belirli bir olay tipine (ve isteğe bağlı cihaz/öznitelik/değer) eşleşir.

    ``value`` eşitlik, ``above``/``below`` eşik karşılaştırması içindir.
    Olayın değeri ``new_value`` (durum değişimi) veya ``value`` (sensör
    raporu) alanından okunur.
    """

    event: str
    device_id: str | None = None
    attribute: str | None = None
    value: Any = None
    above: float | None = None
    below: float | None = None

    @property
    def topic(self) -> str:
        return self.event

    def matches(self, event: DomainEvent) -> bool:
        if event.topic != self.event:
            return False
        if self.device_id is not None and getattr(event, "device_id", None) != self.device_id:
            return False
        if self.attribute is not None and getattr(event, "attribute", None) != self.attribute:
            return False
        observed = getattr(event, "new_value", getattr(event, "value", None))
        if self.value is not None and observed != self.value:
            return False
        try:
            if self.above is not None and (observed is None or not observed > self.above):
                return False
            if self.below is not None and (observed is None or not observed < self.below):
                return False
        except TypeError:
            return False
        return True

    def to_dict(self) -> dict:
        data = {"event": self.event}
        for key in ("device_id", "attribute", "value", "above", "below"):
            if getattr(self, key) is not None:
                data[key] = getattr(self, key)
        return data


@dataclass
class TimeTrigger(Trigger):
    """Her gün (veya seçili günlerde) belirli saatte tetiklenir. 0=Pazartesi."""

    at: str
    weekdays: tuple[int, ...] | None = None

    @property
    def topic(self) -> str:
        return ClockTicked.TOPIC

    def matches(self, event: DomainEvent) -> bool:
        if not isinstance(event, ClockTicked) or event.hhmm != self.at:
            return False
        return self.weekdays is None or event.weekday in self.weekdays

    def to_dict(self) -> dict:
        data: dict = {"time": self.at}
        if self.weekdays is not None:
            data["weekdays"] = list(self.weekdays)
        return data


@dataclass
class SunTrigger(Trigger):
    """Gün doğumu/batımında (± ``offset_minutes``) tetiklenir.

    Konum hesabı Scheduler'daki SunService'te yapılır; tetikleyici yalnızca
    ``ClockTicked`` olayındaki hazır dakika farkını karşılaştırır (saf).
    """

    sun: str  # "sunrise" | "sunset"
    offset_minutes: int = 0
    weekdays: tuple[int, ...] | None = None

    @property
    def topic(self) -> str:
        return ClockTicked.TOPIC

    def matches(self, event: DomainEvent) -> bool:
        if not isinstance(event, ClockTicked):
            return False
        if getattr(event, f"minutes_from_{self.sun}") != self.offset_minutes:
            return False
        return self.weekdays is None or event.weekday in self.weekdays

    def to_dict(self) -> dict:
        data: dict = {"sun": self.sun, "offset_minutes": self.offset_minutes}
        if self.weekdays is not None:
            data["weekdays"] = list(self.weekdays)
        return data
