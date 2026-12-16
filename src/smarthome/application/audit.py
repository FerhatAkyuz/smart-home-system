"""Denetim kaydı (audit trail) — kim, ne zaman, neyi, hangi sonuçla yaptı?

v1.2'deki komut geçmişi (``CommandInvoker``) yalnızca geri alınabilir cihaz
komutlarını, **bellekte** tutuyordu: alarmı kimin kapattığı, kuralı kimin
sildiği, yetkisi olmayan bir işlemi kimin denediği kaydedilmiyor ve yeniden
başlatmada her şey kayboluyordu.

``AuditTrail``:

* ``AuthorizationProxy`` tarafından çağrılır — her API çağrısı oradan geçtiği
  için hiçbir işlem kayıttan kaçamaz (tek geçiş noktası),
* **reddedilen** (yetkisiz) ve **hata veren** denemeleri de yazar,
* PIN/anahtar gibi gizli parametreleri ``***`` ile maskeler,
* olay deposundan **ayrı** bir depoya yazar (SQLite'ta ``audit_log`` tablosu):
  genel olay akışını izleyen misafir denetim kaydını göremez, budama
  politikaları da ayrıdır.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from smarthome.application.ports import EventStore

SENSITIVE_PARAMS = frozenset({"pin", "old_pin", "new_pin", "token", "password", "data"})
TARGET_PARAMS = ("device_id", "rule_id", "scene_id", "user_id", "room_id", "mode")
OUTCOMES = ("ok", "denied", "error")
CSV_FIELDS = ("occurred_at", "actor", "role", "action", "target", "outcome", "error_code", "params")


def redact(params: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in params.items():
        if key in SENSITIVE_PARAMS:
            clean[key] = "***"
        elif isinstance(value, (str, int, float, bool, type(None))):
            clean[key] = value if not isinstance(value, str) or len(value) <= 200 else value[:200] + "…"
        else:
            clean[key] = str(value)[:200]
    return clean


class AuditTrail:
    TOPIC = "audit.action"

    def __init__(self, store: EventStore, now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._store, self._now = store, now

    def record(
        self,
        actor: str,
        role: str,
        action: str,
        params: dict[str, Any] | None = None,
        outcome: str = "ok",
        error_code: str | None = None,
    ) -> dict:
        if outcome not in OUTCOMES:
            raise ValueError(f"Geçersiz sonuç: {outcome}")
        params = redact(params or {})
        target = next((str(params[k]) for k in TARGET_PARAMS if params.get(k) not in (None, "")), None)
        entry = {
            "topic": self.TOPIC,
            "occurred_at": self._now().isoformat(),
            "actor": actor,
            "role": role,
            "action": action,
            "target": target,
            "device_id": target,  # depo bu sütunu indeksler → hedefe göre hızlı filtre
            "outcome": outcome,
            "error_code": error_code,
            "params": params,
        }
        self._store.append(entry)
        return entry

    def query(
        self,
        actor: str | None = None,
        action: str | None = None,
        outcome: str | None = None,
        target: str | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[dict]:
        limit = min(max(limit, 1), 5000)
        rows = self._store.query(limit=max(limit * 20, 2000), device_id=target, since=since)
        out = []
        for row in rows:
            if actor and row.get("actor") != actor:
                continue
            if action and row.get("action") != action:
                continue
            if outcome and row.get("outcome") != outcome:
                continue
            out.append(row)
            if len(out) >= limit:
                break
        return out

    def summary(self, since: datetime | None = None) -> dict:
        rows = self._store.query(limit=50_000, since=since)
        by_outcome = dict.fromkeys(OUTCOMES, 0)
        by_actor: dict[str, int] = {}
        for row in rows:
            by_outcome[row.get("outcome", "ok")] = by_outcome.get(row.get("outcome", "ok"), 0) + 1
            by_actor[row["actor"]] = by_actor.get(row["actor"], 0) + 1
        return {"total": len(rows), "by_outcome": by_outcome, "by_actor": by_actor}

    @staticmethod
    def to_csv(rows: list[dict]) -> str:
        """CSV dışa aktarımı. Hücreler ``= + - @`` ile başlıyorsa tablo programları
        formül olarak çalıştırabilir (CSV injection); başına ``'`` eklenir."""
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            flat = {**row, "params": ";".join(f"{k}={v}" for k, v in row.get("params", {}).items())}
            writer.writerow({k: _safe_cell(flat.get(k)) for k in CSV_FIELDS})
        return buffer.getvalue()


def _safe_cell(value: Any) -> Any:
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value
