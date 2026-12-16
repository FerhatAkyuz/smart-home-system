"""Kural doğrulayıcı — anlamsal (semantik) kontrol ve döngü analizi.

``parser`` yalnızca *sözdizimini* doğrular. v1.0'da var olmayan bir cihaza
işaret eden ya da salt-okunur bir özniteliği yazmaya çalışan kural sorunsuz
kaydediliyor, hata ancak çalışma anında günlüğe düşüyordu. Bu modül kuralı
kaydetmeden önce:

1. **Referansları** doğrular: cihaz var mı, öznitelik bu cihazda var mı,
   ``set`` eyleminin özniteliği yazılabilir mi, değer tipe/aralığa uygun mu,
   sahne ve enerji modu mevcut mu?
2. **Döngüleri** tespit eder: Kural A'nın yazdığı bir öznitelik Kural B'yi
   tetikliyor, B'nin yazdığı da A'yı tetikliyorsa sonsuz bir zincir oluşur.
   Kurallar arasında yönlü bir bağımlılık grafiği kurulur ve DFS ile
   döngü aranır. EventBus'taki kaskad sınırı yalnızca son savunma hattıdır;
   hatayı tasarım anında yakalamak daha iyidir (fail fast).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from smarthome.application.automation.parser import RuleParseError
from smarthome.application.automation.specifications import (
    AndCondition,
    AttributeCondition,
    Condition,
    NotCondition,
    OrCondition,
)
from smarthome.application.automation.triggers import EventTrigger
from smarthome.domain.devices.base import Device
from smarthome.domain.exceptions import SmartHomeError

if TYPE_CHECKING:  # pragma: no cover
    from smarthome.application.automation.engine import Rule

Write = tuple[str, str]  # (device_id, attribute)


@dataclass
class RuleValidator:
    device_lookup: Callable[[str], Device]  # yoksa hata fırlatır
    scene_actions: Callable[[str], list[dict] | None]  # yoksa None
    energy_modes: Callable[[], Iterable[str]]

    # ------------------------------------------------------------ referanslar
    def validate(self, rule: Rule) -> None:
        trigger = rule.trigger
        if isinstance(trigger, EventTrigger) and trigger.device_id is not None:
            device = self._device(trigger.device_id, "tetikleyici")
            if trigger.attribute is not None and trigger.attribute not in device.ATTRIBUTES:
                raise RuleParseError(f"Tetikleyici: {device.id} cihazında '{trigger.attribute}' özniteliği yok")
        for cond in _walk(rule.condition):
            if isinstance(cond, AttributeCondition):
                device = self._device(cond.device_id, "koşul")
                if cond.attribute not in device.ATTRIBUTES:
                    raise RuleParseError(f"Koşul: {device.id} cihazında '{cond.attribute}' özniteliği yok")
        for i, action in enumerate(rule.actions, start=1):
            self._validate_action(i, action)

    def _validate_action(self, index: int, action: dict) -> None:
        kind = action["type"]
        if kind == "set":
            device = self._device(action["device_id"], f"{index}. eylem")
            spec = device.ATTRIBUTES.get(action["attribute"])
            if spec is None:
                raise RuleParseError(f"{index}. eylem: {device.id} cihazında '{action['attribute']}' yok")
            if not spec.writable:
                raise RuleParseError(f"{index}. eylem: {device.id}.{action['attribute']} salt-okunur")
            try:
                spec.coerce(action["attribute"], action["value"])
            except SmartHomeError as exc:
                raise RuleParseError(f"{index}. eylem: {exc}") from None
        elif kind == "fade":
            device = self._device(action["device_id"], f"{index}. eylem")
            attribute = action.get("attribute", "brightness")
            spec = device.ATTRIBUTES.get(attribute)
            if spec is None or spec.kind not in (int, float) or not spec.writable:
                raise RuleParseError(f"{index}. eylem: {device.id}.{attribute} yumuşak geçişe uygun değil")
            try:
                spec.coerce(attribute, action["to"])
            except SmartHomeError as exc:
                raise RuleParseError(f"{index}. eylem: {exc}") from None
        elif kind == "scene" and self.scene_actions(action["scene_id"]) is None:
            raise RuleParseError(f"{index}. eylem: '{action['scene_id']}' sahnesi bulunamadı")
        elif kind == "energy_mode" and action["mode"] not in set(self.energy_modes()):
            raise RuleParseError(f"{index}. eylem: '{action['mode']}' enerji modu yok")

    def _device(self, device_id: str, where: str) -> Device:
        try:
            return self.device_lookup(device_id)
        except SmartHomeError:
            raise RuleParseError(f"{where.capitalize()}: '{device_id}' cihazı bulunamadı") from None

    # ---------------------------------------------------------------- grafik
    def writes_of(self, rule: Rule) -> set[Write]:
        """Kuralın (sahneler dahil) değiştirebileceği öznitelikler."""
        writes: set[Write] = set()
        for action in rule.actions:
            if action["type"] == "set":
                writes.add((action["device_id"], action["attribute"]))
            elif action["type"] == "fade":
                writes.add((action["device_id"], action.get("attribute", "brightness")))
            elif action["type"] == "scene":
                for a in self.scene_actions(action["scene_id"]) or []:
                    writes.add((a["device_id"], a["attribute"]))
        return writes

    @staticmethod
    def listens_to(rule: Rule, write: Write) -> bool:
        t = rule.trigger
        if not isinstance(t, EventTrigger) or t.event != "device.state_changed":
            return False
        return (t.device_id in (None, write[0])) and (t.attribute in (None, write[1]))

    def dependency_graph(self, rules: list[Rule]) -> dict[str, list[str]]:
        """Kenar A → B: A'nın yazdığı bir öznitelik B'yi tetikleyebilir."""
        enabled = [r for r in rules if r.enabled]
        graph: dict[str, list[str]] = {r.id: [] for r in enabled}
        for a in enabled:
            writes = self.writes_of(a)
            for b in enabled:
                if any(self.listens_to(b, w) for w in writes):
                    graph[a.id].append(b.id)
        return graph

    @staticmethod
    def find_cycle(graph: dict[str, list[str]]) -> list[str] | None:
        WHITE, GREY, BLACK = 0, 1, 2
        color = dict.fromkeys(graph, WHITE)
        stack: list[str] = []

        def dfs(node: str) -> list[str] | None:
            color[node] = GREY
            stack.append(node)
            for nxt in graph.get(node, []):
                if color.get(nxt) == GREY:
                    return [*stack[stack.index(nxt) :], nxt]
                if color.get(nxt) == WHITE:
                    found = dfs(nxt)
                    if found:
                        return found
            stack.pop()
            color[node] = BLACK
            return None

        for node in graph:
            if color[node] == WHITE:
                cycle = dfs(node)
                if cycle:
                    return cycle
        return None

    def ensure_acyclic(self, rules: list[Rule]) -> None:
        cycle = self.find_cycle(self.dependency_graph(rules))
        if cycle:
            names = {r.id: r.name for r in rules}
            chain = " → ".join(names.get(c, c) for c in cycle)
            raise RuleParseError(f"Kurallar sonsuz döngü oluşturuyor: {chain}")

    def analysis(self, rules: list[Rule]) -> dict[str, Any]:
        graph = self.dependency_graph(rules)
        return {
            "edges": [{"from": a, "to": b} for a, targets in graph.items() for b in targets],
            "cycle": self.find_cycle(graph),
        }


def _walk(cond: Condition) -> Iterable[Condition]:
    yield cond
    if isinstance(cond, (AndCondition, OrCondition)):
        for part in cond.parts:
            yield from _walk(part)
    elif isinstance(cond, NotCondition):
        yield from _walk(cond.inner)
