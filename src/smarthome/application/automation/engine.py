"""Kural motoru.

``RuleEngine`` EventBus'a joker abone olur (Observer). Her olayda:

1. Etkin kurallardan tetikleyicisi eşleşenleri bulur,
2. Bekleme süresi (cooldown) dolmuş mu bakar,
3. Koşul ağacını (Specification) değerlendirir,
4. Eylemleri ``ActionExecutor`` aracılığıyla çalıştırır ve ``RuleFired``
   olayı yayınlar.

``ActionExecutor`` eylem tiplerini işleyici fonksiyonlara eşleyen bir kayıt
defteridir; motor sahne/enerji/bildirim servislerini *tanımaz*. Yeni bir
eylem tipi eklemek motoru değiştirmeyi gerektirmez (Open/Closed).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from smarthome.application.automation.parser import (
    RuleParseError,
    parse_action,
    parse_condition,
    parse_trigger,
)
from smarthome.application.automation.specifications import Condition, RuleContext
from smarthome.application.automation.triggers import Trigger
from smarthome.application.event_bus import EventBus
from smarthome.application.ports import KeyValueStore
from smarthome.domain.events import DomainEvent, RuleFired
from smarthome.domain.exceptions import RuleNotFoundError

if TYPE_CHECKING:  # pragma: no cover
    from smarthome.application.automation.validation import RuleValidator
    from smarthome.application.scheduler import Scheduler

logger = logging.getLogger(__name__)

Clock = Callable[[], datetime]


@dataclass
class Rule:
    id: str
    name: str
    trigger: Trigger
    condition: Condition
    actions: list[dict]
    enabled: bool = True
    cooldown_seconds: int = 0
    description: str = ""
    last_fired_at: datetime | None = field(default=None, compare=False)
    fire_count: int = field(default=0, compare=False)

    @classmethod
    def from_dict(cls, data: dict) -> Rule:
        if not str(data.get("name", "")).strip():
            raise RuleParseError("Kural adı zorunlu")
        actions = data.get("actions")
        if not isinstance(actions, list) or not actions:
            raise RuleParseError("Kural en az bir eylem içermeli")
        cooldown = data.get("cooldown_seconds", 0)
        if not isinstance(cooldown, int) or cooldown < 0:
            raise RuleParseError("cooldown_seconds negatif olmayan tam sayı olmalı")
        rule = cls(
            id=data.get("id") or uuid.uuid4().hex[:10],
            name=data["name"].strip(),
            trigger=parse_trigger(data.get("trigger")),
            condition=parse_condition(data.get("condition")),
            actions=[parse_action(a) for a in actions],
            enabled=bool(data.get("enabled", True)),
            cooldown_seconds=cooldown,
            description=data.get("description", ""),
        )
        if data.get("last_fired_at"):
            rule.last_fired_at = datetime.fromisoformat(data["last_fired_at"])
        rule.fire_count = int(data.get("fire_count", 0))
        return rule

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "enabled": self.enabled,
            "trigger": self.trigger.to_dict(),
            "condition": self.condition.to_dict(),
            "actions": self.actions,
            "cooldown_seconds": self.cooldown_seconds,
            "last_fired_at": self.last_fired_at.isoformat() if self.last_fired_at else None,
            "fire_count": self.fire_count,
        }

    def in_cooldown(self, now: datetime) -> bool:
        if not self.cooldown_seconds or self.last_fired_at is None:
            return False
        return now - self.last_fired_at < timedelta(seconds=self.cooldown_seconds)


RULE_ACTION_TASK = "rule_action"


def _describe(action: dict) -> str:
    if action["type"] == "set":
        return f"{action['device_id']}.{action['attribute']} = {action['value']!r}"
    return f"{action['type']}: {action.get('scene_id') or action.get('mode') or action.get('message')}"


class ActionExecutor:
    def __init__(self) -> None:
        self._handlers: dict[str, Callable[[dict, str], Any]] = {}

    def register(self, action_type: str, handler: Callable[[dict, str], Any]) -> None:
        self._handlers[action_type] = handler

    def supports(self, action_type: str) -> bool:
        return action_type in self._handlers

    def execute(self, action: dict, actor: str) -> Any:
        handler = self._handlers.get(action["type"])
        if handler is None:
            raise RuleParseError(f"Desteklenmeyen eylem tipi: {action['type']}")
        return handler(action, actor)


class RuleService:
    """Kuralların CRUD işlemleri (kalıcılık KeyValueStore üzerinden)."""

    NAMESPACE = "rules"

    def __init__(self, store: KeyValueStore, validator: RuleValidator | None = None) -> None:
        self._store = store
        self.validator = validator
        # v1.2 performans: ayrıştırılmış kurallar önbelleği + konu indeksi.
        # Önceden her olayda tüm kurallar JSON'dan yeniden ayrıştırılıyordu (500 kuralda 7 ms/olay).
        self._cache: dict[str, Rule] | None = None
        self._by_topic: dict[str, list[Rule]] | None = None

    def _load(self) -> dict[str, Rule]:
        if self._cache is None:
            self._cache = {k: Rule.from_dict(v) for k, v in self._store.all(self.NAMESPACE).items()}
            self._by_topic = None
        return self._cache

    def candidates(self, topic: str) -> list[Rule]:
        """Bu konuyu dinleyen etkin kurallar (önbellekten, ayrıştırma yok)."""
        cache = self._load()
        if self._by_topic is None:
            index: dict[str, list[Rule]] = {}
            for rule in cache.values():
                if rule.enabled:
                    index.setdefault(rule.trigger.topic, []).append(rule)
            self._by_topic = index
        return self._by_topic.get(topic, [])

    def _check(self, rule: Rule) -> None:
        """Anlamsal doğrulama + döngü analizi (doğrulayıcı verilmişse)."""
        if self.validator is None:
            return
        self.validator.validate(rule)
        if rule.enabled:
            others = [r for r in self.list() if r.id != rule.id]
            self.validator.ensure_acyclic([*others, rule])

    def analysis(self) -> dict:
        if self.validator is None:
            return {"edges": [], "cycle": None}
        return self.validator.analysis(self.list())

    def list(self) -> list[Rule]:
        """Önbellekteki kurallar (salt okunur kullanım içindir; değiştirmek için ``get``)."""
        return list(self._load().values())

    def get(self, rule_id: str) -> Rule:
        """Değiştirilebilir bir kopya döndürür: doğrulama başarısız olursa önbellek bozulmaz."""
        rule = self._load().get(rule_id)
        if rule is None:
            raise RuleNotFoundError(f"Kural bulunamadı: {rule_id}")
        return Rule.from_dict(rule.to_dict())

    def create(self, data: dict) -> Rule:
        rule = Rule.from_dict({**data, "id": data.get("id")})
        self._check(rule)
        self.save(rule)
        return rule

    def save(self, rule: Rule) -> None:
        self._store.put(self.NAMESPACE, rule.id, rule.to_dict())
        cache = self._load()
        previous = cache.get(rule.id)
        cache[rule.id] = rule
        if previous is None or previous is not rule or previous.enabled != rule.enabled:
            self._by_topic = None  # yapısal değişiklik → indeksi yeniden kur

    def update(self, rule_id: str, data: dict) -> Rule:
        current = self.get(rule_id).to_dict()
        rule = Rule.from_dict({**current, **data, "id": rule_id})
        self._check(rule)
        self.save(rule)
        return rule

    def set_enabled(self, rule_id: str, enabled: bool) -> Rule:
        rule = self.get(rule_id)
        rule.enabled = enabled
        if enabled:
            self._check(rule)
        self.save(rule)
        return rule

    def delete(self, rule_id: str) -> None:
        if not self._store.remove(self.NAMESPACE, rule_id):
            raise RuleNotFoundError(f"Kural bulunamadı: {rule_id}")
        self._load().pop(rule_id, None)
        self._by_topic = None


class RuleEngine:
    def __init__(
        self,
        rules: RuleService,
        executor: ActionExecutor,
        bus: EventBus,
        device_state: Callable[[str, str], Any],
        security_mode: Callable[[], str],
        clock: Clock = datetime.now,
        scheduler: Scheduler | None = None,
        context_extras: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._context_extras = context_extras
        self._scheduler = scheduler
        if scheduler is not None:
            scheduler.register_handler(RULE_ACTION_TASK, lambda p: self._executor.execute(p["action"], p["actor"]))
        self._rules = rules
        self._executor = executor
        self._bus = bus
        self._device_state = device_state
        self._security_mode = security_mode
        self._clock = clock
        self.log: list[dict] = []
        self._unsubscribe: Callable[[], None] | None = None

    def start(self) -> None:
        if self._unsubscribe is None:
            self._unsubscribe = self._bus.subscribe("*", self.on_event)

    def stop(self) -> None:
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None

    def on_event(self, event: DomainEvent) -> None:
        if isinstance(event, RuleFired):
            return  # kendi olaylarımızla kural tetiklemeyiz
        now = self._clock()
        for rule in list(self._rules.candidates(event.topic)):  # yalnızca bu konuyu dinleyen kurallar
            if not rule.enabled or not rule.trigger.matches(event) or rule.in_cooldown(now):
                continue
            ctx = RuleContext(
                event=event,
                device_state=self._device_state,
                security_mode=self._security_mode(),
                now=now,
                extras=self._context_extras() if self._context_extras else {},
            )
            if not rule.condition.is_satisfied_by(ctx):
                continue
            self._fire(rule, event, now)

    def run_now(self, rule_id: str) -> dict:
        """Kuralı tetikleyici/koşuldan bağımsız elle çalıştırır (test/demo)."""
        rule = self._rules.get(rule_id)
        return self._fire(rule, None, self._clock())

    def _fire(self, rule: Rule, event: DomainEvent | None, now: datetime) -> dict:
        rule.last_fired_at = now
        rule.fire_count += 1
        self._rules.save(rule)
        errors = []
        actor = f"rule:{rule.id}"
        for index, action in enumerate(rule.actions):
            delay = action.get("delay_seconds", 0)
            if delay and self._scheduler is not None:
                # Aynı anahtar → kural yeniden tetiklenirse süre sıfırlanır
                self._scheduler.schedule_task(
                    f"{actor}:{index}",
                    delay,
                    RULE_ACTION_TASK,
                    {"action": action, "actor": actor},
                    description=f"{rule.name} → {_describe(action)}",
                )
                continue
            try:
                self._executor.execute(action, actor=actor)
            except Exception as exc:
                logger.warning("Kural '%s' eylemi başarısız: %s", rule.name, exc)
                errors.append(str(exc))
        entry = {
            "rule_id": rule.id,
            "rule_name": rule.name,
            "at": now.isoformat(timespec="seconds"),
            "trigger": event.topic if event else "manual",
            "errors": errors,
        }
        self.log.append(entry)
        del self.log[:-200]
        self._bus.publish(
            RuleFired(rule_id=rule.id, rule_name=rule.name, trigger_event_id=event.event_id if event else "manual")
        )
        return entry
