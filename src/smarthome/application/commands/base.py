"""Command deseninin çekirdeği: soyut komut ve çağırıcı (Invoker).

``CommandInvoker`` çalıştırılan komutları **kullanıcı başına** ayrı bir
geçmiş yığınında tutar ve undo/redo sağlar:

* Misafirin "geri al" demesi yöneticinin son işlemini geri almaz; herkes
  yalnızca kendi işlemlerini geri alır.
* Geri almadan önce ``Command.check_undo()`` çağrılır. Komutun yazdığı
  değer bu arada başka biri (kullanıcı, kural, sensör) tarafından
  değiştirildiyse ``UndoConflictError`` fırlatılır; böylece geri alma,
  başkasının daha yeni değişikliğini sessizce ezmez.
* Tüm işlemler ortak bir denetim (audit) kaydında da tutulur.
"""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import UTC, datetime

from smarthome.domain.exceptions import NothingToRedoError, NothingToUndoError


class Command(ABC):
    @abstractmethod
    def execute(self) -> None: ...

    @abstractmethod
    def undo(self) -> None: ...

    @property
    @abstractmethod
    def description(self) -> str: ...

    @property
    def undoable(self) -> bool:
        return True

    def check_undo(self) -> None:
        """Geri alma güvenli değilse ``UndoConflictError`` fırlatır (varsayılan: her zaman güvenli)."""

    def snapshot(self) -> None:
        """Komutun bıraktığı son durumu kaydeder (çakışma tespiti için)."""


@dataclass
class CommandRecord:
    description: str
    actor: str
    executed_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    undone: bool = False

    def to_dict(self) -> dict:
        return dict(self.__dict__)


Entry = tuple[Command, CommandRecord]


class CommandInvoker:
    def __init__(self, max_history: int = 100) -> None:
        self._max_history = max_history
        self._undo: dict[str, deque[Entry]] = defaultdict(lambda: deque(maxlen=max_history))
        self._redo: dict[str, list[Entry]] = defaultdict(list)
        self._audit: deque[CommandRecord] = deque(maxlen=max_history * 5)
        self._lock = threading.RLock()

    def execute(self, command: Command, actor: str = "system") -> CommandRecord:
        with self._lock:
            command.execute()
            record = CommandRecord(description=command.description, actor=actor)
            self._audit.append(record)
            if command.undoable:
                self._undo[actor].append((command, record))
                self._redo[actor].clear()
            return record

    def undo(self, actor: str = "system") -> CommandRecord:
        with self._lock:
            stack = self._undo[actor]
            if not stack:
                raise NothingToUndoError("Geri alınacak işleminiz yok")
            command, record = stack[-1]
            command.check_undo()  # çakışma varsa yığın bozulmadan hata fırlar
            stack.pop()
            command.undo()
            record.undone = True
            self._redo[actor].append((command, record))
            return self._log(f"GERİ AL: {command.description}", actor)

    def redo(self, actor: str = "system") -> CommandRecord:
        with self._lock:
            stack = self._redo[actor]
            if not stack:
                raise NothingToRedoError("Yinelenecek işleminiz yok")
            command, record = stack.pop()
            command.execute()
            record.undone = False
            self._undo[actor].append((command, record))
            return self._log(f"YİNELE: {command.description}", actor)

    def clear(self) -> None:
        """Tüm kullanıcıların geri alma geçmişini temizler (ör. yedekten dönüşte)."""
        with self._lock:
            self._undo.clear()
            self._redo.clear()

    def discard(self, actor: str) -> int:
        """Bir kullanıcının geri alma geçmişini temizler (ör. çakışmadan sonra)."""
        with self._lock:
            count = len(self._undo[actor])
            self._undo[actor].clear()
            self._redo[actor].clear()
            return count

    def _log(self, description: str, actor: str) -> CommandRecord:
        record = CommandRecord(description=description, actor=actor)
        self._audit.append(record)
        return record

    def can_undo(self, actor: str = "system") -> bool:
        return bool(self._undo.get(actor))

    def can_redo(self, actor: str = "system") -> bool:
        return bool(self._redo.get(actor))

    def history(self, limit: int = 50, actor: str | None = None) -> list[dict]:
        items = [r for r in self._audit if actor is None or r.actor == actor]
        return [r.to_dict() for r in items[-limit:]][::-1]
