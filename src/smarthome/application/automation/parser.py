"""JSON kural tanımlarını nesne ağacına çeviren ayrıştırıcı (Interpreter).

Örnek kural JSON'u::

    {
      "name": "Gece hareket ışığı",
      "trigger":   {"event": "sensor.reported", "device_id": "motion-salon",
                    "attribute": "motion", "value": true},
      "condition": {"all": [{"time_between": ["22:00", "06:00"]},
                            {"not": {"security_mode": "armed_away"}}]},
      "actions":   [{"type": "set", "device_id": "light-salon",
                     "attribute": "brightness", "value": 20}],
      "cooldown_seconds": 60
    }
"""

from __future__ import annotations

import re
from typing import Any

from smarthome.application.automation.specifications import (
    OPERATORS,
    AlwaysTrue,
    AndCondition,
    AttributeCondition,
    Condition,
    NotCondition,
    OrCondition,
    PresenceCondition,
    SecurityModeCondition,
    SunCondition,
    TimeWindowCondition,
)
from smarthome.application.automation.triggers import EventTrigger, SunTrigger, TimeTrigger, Trigger
from smarthome.domain.exceptions import InvalidValueError

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
ACTION_TYPES = {"set", "scene", "notify", "energy_mode", "fade"}


class RuleParseError(InvalidValueError):
    code = "RULE_PARSE_ERROR"


def _hhmm(value: Any) -> str:
    if not isinstance(value, str) or not _HHMM.match(value):
        raise RuleParseError(f"Saat SS:DD formatında olmalı: {value!r}")
    return value


def parse_trigger(data: Any) -> Trigger:
    if not isinstance(data, dict):
        raise RuleParseError("trigger bir nesne olmalı")
    if "time" in data:
        weekdays = data.get("weekdays")
        if weekdays is not None and (not isinstance(weekdays, list) or any(d not in range(7) for d in weekdays)):
            raise RuleParseError("weekdays 0-6 arası sayılardan oluşan liste olmalı")
        return TimeTrigger(at=_hhmm(data["time"]), weekdays=tuple(weekdays) if weekdays is not None else None)
    if "sun" in data:
        unknown = set(data) - {"sun", "offset_minutes", "weekdays"}
        if unknown:
            raise RuleParseError(f"Bilinmeyen trigger alanları: {', '.join(sorted(unknown))}")
        if data["sun"] not in ("sunrise", "sunset"):
            raise RuleParseError("sun 'sunrise' veya 'sunset' olmalı")
        offset = data.get("offset_minutes", 0)
        if isinstance(offset, bool) or not isinstance(offset, int) or not -720 <= offset <= 720:
            raise RuleParseError("offset_minutes -720..720 arası tam sayı olmalı")
        weekdays = data.get("weekdays")
        if weekdays is not None and (not isinstance(weekdays, list) or any(d not in range(7) for d in weekdays)):
            raise RuleParseError("weekdays 0-6 arası sayılardan oluşan liste olmalı")
        return SunTrigger(data["sun"], offset, tuple(weekdays) if weekdays is not None else None)
    if "event" in data:
        allowed = {"event", "device_id", "attribute", "value", "above", "below"}
        unknown = set(data) - allowed
        if unknown:
            raise RuleParseError(f"Bilinmeyen trigger alanları: {', '.join(sorted(unknown))}")
        return EventTrigger(**data)
    raise RuleParseError("trigger 'event', 'time' veya 'sun' alanı içermeli")


def parse_condition(data: dict | None) -> Condition:
    if not data:
        return AlwaysTrue()
    if not isinstance(data, dict) or len(data) == 0:
        raise RuleParseError("condition bir nesne olmalı")
    if "all" in data:
        return AndCondition([parse_condition(c) for c in _as_list(data["all"], "all")])
    if "any" in data:
        return OrCondition([parse_condition(c) for c in _as_list(data["any"], "any")])
    if "not" in data:
        return NotCondition(parse_condition(data["not"]))
    if "time_between" in data:
        window = data["time_between"]
        if not isinstance(window, list) or len(window) != 2:
            raise RuleParseError("time_between iki elemanlı liste olmalı")
        return TimeWindowCondition(_hhmm(window[0]), _hhmm(window[1]))
    if "sun" in data:
        if data["sun"] not in ("dark", "light"):
            raise RuleParseError("Güneş koşulu 'dark' veya 'light' olmalı")
        return SunCondition(data["sun"])
    if "presence" in data:
        if data["presence"] not in ("home", "away"):
            raise RuleParseError("Varlık koşulu 'home' veya 'away' olmalı")
        return PresenceCondition(data["presence"])
    if "security_mode" in data:
        modes = data["security_mode"]
        modes = modes if isinstance(modes, list) else [modes]
        return SecurityModeCondition(*modes)
    if "device" in data:
        op = data.get("op", "==")
        if op not in OPERATORS:
            raise RuleParseError(f"Geçersiz operatör: {op}")
        if "attribute" not in data or "value" not in data:
            raise RuleParseError("Cihaz koşulu 'attribute' ve 'value' içermeli")
        return AttributeCondition(data["device"], data["attribute"], op, data["value"])
    raise RuleParseError(f"Tanınmayan koşul: {data}")


def parse_action(data: dict) -> dict:
    if not isinstance(data, dict) or data.get("type") not in ACTION_TYPES:
        raise RuleParseError(f"Eylem tipi şunlardan biri olmalı: {', '.join(sorted(ACTION_TYPES))}")
    required = {
        "set": ("device_id", "attribute", "value"),
        "scene": ("scene_id",),
        "notify": ("message",),
        "energy_mode": ("mode",),
        "fade": ("device_id", "to", "duration_seconds"),
    }[data["type"]]
    missing = [k for k in required if k not in data]
    if missing:
        raise RuleParseError(f"'{data['type']}' eylemi için eksik alan(lar): {', '.join(missing)}")
    delay = data.get("delay_seconds", 0)
    if isinstance(delay, bool) or not isinstance(delay, int) or not 0 <= delay <= 86400:
        raise RuleParseError("delay_seconds 0-86400 arası tam sayı olmalı")
    if data["type"] == "fade":
        duration = data["duration_seconds"]
        if isinstance(duration, bool) or not isinstance(duration, int) or not 0 <= duration <= 10800:
            raise RuleParseError("duration_seconds 0-10800 arası tam sayı olmalı")
        if data.get("curve", "perceptual") not in ("linear", "perceptual"):
            raise RuleParseError("curve 'linear' veya 'perceptual' olmalı")
    return dict(data)


def _as_list(value: Any, name: str) -> list:
    if not isinstance(value, list) or not value:
        raise RuleParseError(f"'{name}' boş olmayan bir liste olmalı")
    return value
