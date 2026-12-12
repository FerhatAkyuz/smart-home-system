"""Command deseninin çekirdeği: soyut komut ve çağırıcı (Invoker).

``CommandInvoker`` çalıştırılan komutları bir geçmiş yığınında tutar ve
**undo/redo** sağlar. Kullanıcının "son işlemi geri al" demesi, sahne
aktivasyonunun tek tıkla geri alınması gibi özellikler buradan gelir.
"""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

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


@dataclass
class CommandRecord:
    description: str
    actor: str
    executed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    undone: bool = False

    def to_dict(self) -> dict:
        return dict(self.__dict__)


class CommandInvoker:
    def __init__(self, max_history: int = 100) -> None:
        self._undo_stack: deque[tuple[Command, CommandRecord]] = deque(maxlen=max_history)
        self._redo_stack: list[tuple[Command, CommandRecord]] = []
        self._audit: deque[CommandRecord] = deque(maxlen=max_history * 5)
        self._lock = threading.RLock()

    def execute(self, command: Command, actor: str = "system") -> CommandRecord:
        with self._lock:
            command.execute()
            record = CommandRecord(description=command.description, actor=actor)
            self._audit.append(record)
            if command.undoable:
                self._undo_stack.append((command, record))
                self._redo_stack.clear()
            return record

    def undo(self, actor: str = "system") -> CommandRecord:
        with self._lock:
            if not self._undo_stack:
                raise NothingToUndoError("Geri alınacak işlem yok")
            command, record = self._undo_stack.pop()
            command.undo()
            record.undone = True
            self._redo_stack.append((command, record))
            undo_record = CommandRecord(description=f"GERİ AL: {command.description}", actor=actor)
            self._audit.append(undo_record)
            return undo_record

    def redo(self, actor: str = "system") -> CommandRecord:
        with self._lock:
            if not self._redo_stack:
                raise NothingToRedoError("Yinelenecek işlem yok")
            command, record = self._redo_stack.pop()
            command.execute()
            record.undone = False
            self._undo_stack.append((command, record))
            redo_record = CommandRecord(description=f"YİNELE: {command.description}", actor=actor)
            self._audit.append(redo_record)
            return redo_record

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def history(self, limit: int = 50) -> list[dict]:
        return [r.to_dict() for r in list(self._audit)[-limit:]][::-1]
