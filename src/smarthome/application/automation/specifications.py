"""Kural koşulları — Specification deseni.

Her koşul ``is_satisfied_by(context)`` ile değerlendirilir ve ``&``, ``|``,
``~`` operatörleriyle birleştirilebilir::

    (AttributeCondition("temp-salon", "temperature", ">", 26)
        & ~SecurityModeCondition("armed_away")) | TimeWindowCondition("22:00", "06:00")

Birleştirilmiş koşullar da birer ``Condition`` olduğu için yapı bir
**Composite** ağacıdır; JSON'dan bu ağacı kuran ``parser`` modülü ise basit
bir **Interpreter** örneğidir.
"""

from __future__ import annotations

import operator
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Any

from smarthome.domain.events import DomainEvent

OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}


@dataclass
class RuleContext:
    """Koşul değerlendirmesi için gereken anlık bilgi."""

    event: DomainEvent | None
    device_state: Callable[[str, str], Any]  # (device_id, attribute) -> value
    security_mode: str
    now: datetime
    extras: dict = field(default_factory=dict)


class Condition(ABC):
    @abstractmethod
    def is_satisfied_by(self, ctx: RuleContext) -> bool: ...

    @abstractmethod
    def to_dict(self) -> dict: ...

    def __and__(self, other: Condition) -> Condition:
        return AndCondition([self, other])

    def __or__(self, other: Condition) -> Condition:
        return OrCondition([self, other])

    def __invert__(self) -> Condition:
        return NotCondition(self)


class AlwaysTrue(Condition):
    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        return True

    def to_dict(self) -> dict:
        return {}


@dataclass
class AttributeCondition(Condition):
    device_id: str
    attribute: str
    op: str
    value: Any

    def __post_init__(self) -> None:
        if self.op not in OPERATORS:
            raise ValueError(f"Geçersiz operatör: {self.op}")

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        try:
            current = ctx.device_state(self.device_id, self.attribute)
            return bool(OPERATORS[self.op](current, self.value))
        except Exception:  # cihaz silinmiş / tip uyumsuz → koşul sağlanmaz
            return False

    def to_dict(self) -> dict:
        return {"device": self.device_id, "attribute": self.attribute, "op": self.op, "value": self.value}


@dataclass
class TimeWindowCondition(Condition):
    """[start, end) saat aralığı; gece yarısını aşan aralıkları destekler (22:00-06:00)."""

    start: str
    end: str

    def __post_init__(self) -> None:
        self._start = time.fromisoformat(self.start)
        self._end = time.fromisoformat(self.end)

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        now = ctx.now.time().replace(second=0, microsecond=0)
        if self._start <= self._end:
            return self._start <= now < self._end
        return now >= self._start or now < self._end

    def to_dict(self) -> dict:
        return {"time_between": [self.start, self.end]}


@dataclass
class SecurityModeCondition(Condition):
    modes: tuple[str, ...]

    def __init__(self, *modes: str) -> None:
        self.modes = tuple(modes)

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        return ctx.security_mode in self.modes

    def to_dict(self) -> dict:
        return {"security_mode": list(self.modes) if len(self.modes) > 1 else self.modes[0]}


@dataclass
class SunCondition(Condition):
    """``{"sun": "dark"}`` veya ``{"sun": "light"}`` — konuma göre hava karanlık mı?"""

    state: str  # "dark" | "light"

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        is_dark = ctx.extras.get("is_dark")
        if is_dark is None:
            return False  # güneş bilgisi yoksa koşul sağlanmaz
        return bool(is_dark) == (self.state == "dark")

    def to_dict(self) -> dict:
        return {"sun": self.state}


@dataclass
class PresenceCondition(Condition):
    """``{"presence": "home"}`` (evde en az bir kişi var) veya ``"away"`` (ev boş)."""

    state: str  # "home" | "away"

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        occupied = ctx.extras.get("occupied")
        if occupied is None:
            return False  # varlık bilgisi yoksa koşul sağlanmaz
        return bool(occupied) == (self.state == "home")

    def to_dict(self) -> dict:
        return {"presence": self.state}


@dataclass
class AndCondition(Condition):
    parts: list[Condition]

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        return all(p.is_satisfied_by(ctx) for p in self.parts)

    def to_dict(self) -> dict:
        return {"all": [p.to_dict() for p in self.parts]}


@dataclass
class OrCondition(Condition):
    parts: list[Condition]

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        return any(p.is_satisfied_by(ctx) for p in self.parts)

    def to_dict(self) -> dict:
        return {"any": [p.to_dict() for p in self.parts]}


@dataclass
class NotCondition(Condition):
    inner: Condition

    def is_satisfied_by(self, ctx: RuleContext) -> bool:
        return not self.inner.is_satisfied_by(ctx)

    def to_dict(self) -> dict:
        return {"not": self.inner.to_dict()}
