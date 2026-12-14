"""Olay geçmişi — EventBus'ı dinleyip ``EventStore`` portuna yazar.

v1.0'da olaylar yalnızca 500 elemanlı bir bellek arabelleğindeydi ve
yeniden başlatmada kayboluyordu. Artık kayıt bir **port** üzerinden yapılır:
bellek içi veya SQLite adaptörü takılabilir (Hexagonal mimari). Böylece
"dün gece ön kapı kaç kez açıldı?" gibi sorular yeniden başlatmadan sonra da
cevaplanabilir.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from smarthome.application.event_bus import EventBus
from smarthome.application.ports import EventStore
from smarthome.domain.events import DomainEvent


class EventLog:
    def __init__(self, bus: EventBus, store: EventStore) -> None:
        self._store = store
        bus.subscribe("*", self._record)

    def _record(self, event: DomainEvent) -> None:
        if event.NOISE:
            return  # saat/nabız gibi yüksek frekanslı olaylar
        self._store.append(jsonable(event.to_dict()))

    def recent(
        self,
        limit: int = 50,
        topic_prefix: str | None = None,
        device_id: str | None = None,
        since: datetime | None = None,
    ) -> list[dict]:
        return self._store.query(limit=limit, topic_prefix=topic_prefix, device_id=device_id, since=since)

    def stats(self, since: datetime | None = None) -> dict[str, int]:
        return self._store.count_by_topic(since)

    def __len__(self) -> int:
        return self._store.count()


def jsonable(data: dict) -> dict[str, Any]:
    out = {}
    for k, v in data.items():
        out[k] = v if isinstance(v, (str, int, float, bool, type(None), list, dict)) else str(v)
    return out


_jsonable = jsonable  # geriye dönük uyumluluk
