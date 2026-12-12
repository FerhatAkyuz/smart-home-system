"""Command dekoratörleri — Decorator deseni.

Komutun kendisini değiştirmeden ona davranış ekler: loglama, yeniden
deneme. Dekoratörler de ``Command`` olduğundan iç içe sarılabilir::

    LoggingCommand(RetryCommand(SetAttributeCommand(...), attempts=3))
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from smarthome.application.commands.base import Command

logger = logging.getLogger("smarthome.commands")


class CommandDecorator(Command):
    def __init__(self, inner: Command) -> None:
        self._inner = inner

    def execute(self) -> None:
        self._inner.execute()

    def undo(self) -> None:
        self._inner.undo()

    @property
    def description(self) -> str:
        return self._inner.description

    @property
    def undoable(self) -> bool:
        return self._inner.undoable

    def check_undo(self) -> None:
        self._inner.check_undo()

    def snapshot(self) -> None:
        self._inner.snapshot()


class LoggingCommand(CommandDecorator):
    def __init__(self, inner: Command, sink: Callable[[str], None] | None = None) -> None:
        super().__init__(inner)
        self._sink = sink or logger.info

    def execute(self) -> None:
        started = time.perf_counter()
        try:
            super().execute()
        except Exception as exc:
            self._sink(f"HATA  {self.description}: {exc}")
            raise
        self._sink(f"OK    {self.description} ({(time.perf_counter() - started) * 1000:.1f} ms)")

    def undo(self) -> None:
        super().undo()
        self._sink(f"UNDO  {self.description}")


class RetryCommand(CommandDecorator):
    """Geçici ağ hatalarında (ConnectionError/TimeoutError) komutu tekrar dener."""

    TRANSIENT = (ConnectionError, TimeoutError)

    def __init__(self, inner: Command, attempts: int = 3, delay_seconds: float = 0.0) -> None:
        super().__init__(inner)
        self.attempts = max(1, attempts)
        self.delay_seconds = delay_seconds
        self.tries = 0

    def execute(self) -> None:
        self.tries = 0
        while True:
            self.tries += 1
            try:
                return super().execute()
            except self.TRANSIENT:
                if self.tries >= self.attempts:
                    raise
                if self.delay_seconds:
                    time.sleep(self.delay_seconds)
