"""Somut cihaz komutları ve MacroCommand (Composite + Command)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from smarthome.application.commands.base import Command
from smarthome.application.devices import DeviceService
from smarthome.domain.exceptions import UndoConflictError

_UNSET = object()


class SetAttributeCommand(Command):
    """Bir cihazın bir özniteliğini değiştirir; eski değeri saklayarak geri alır."""

    def __init__(
        self, devices: DeviceService, device_id: str, attribute: str, value: Any, expected_version: int | None = None
    ) -> None:
        self._devices = devices
        self._expected_version = expected_version  # yalnızca ilk çalıştırmada denetlenir
        self.device_id = device_id
        self.attribute = attribute
        self.value = value
        self._previous: Any = _UNSET
        self._applied: Any = _UNSET

    def execute(self) -> None:
        self._previous = self._devices.set_attribute(
            self.device_id, self.attribute, self.value, expected_version=self._expected_version
        )
        self._expected_version = None  # redo, kullanıcının kendi işlemidir; tekrar denetlenmez
        self.snapshot()

    def snapshot(self) -> None:
        self._applied = self._devices.get(self.device_id).get(self.attribute)

    def check_undo(self) -> None:
        if self._applied is _UNSET:
            return
        current = self._devices.get(self.device_id).get(self.attribute)
        if current != self._applied:
            raise UndoConflictError(
                f"{self.device_id}.{self.attribute} bu arada değişti ({self._applied!r} → {current!r}); "
                "geri alma başkasının değişikliğini ezeceği için iptal edildi"
            )

    def undo(self) -> None:
        if self._previous is _UNSET:
            return
        self._devices.set_attribute(self.device_id, self.attribute, self._previous)

    @property
    def description(self) -> str:
        return f"{self.device_id}.{self.attribute} = {self.value!r}"


def turn_on(devices: DeviceService, device_id: str) -> SetAttributeCommand:
    return SetAttributeCommand(devices, device_id, "power", True)


def turn_off(devices: DeviceService, device_id: str) -> SetAttributeCommand:
    return SetAttributeCommand(devices, device_id, "power", False)


class MacroCommand(Command):
    """Birden çok komutu tek bir *atomik* işlem olarak çalıştırır.

    Bir alt komut başarısız olursa, o ana kadar çalışmış olanlar ters
    sırada geri alınır (telafi / compensating transaction) ve hata yeniden
    fırlatılır. ``best_effort=True`` ise hatalı komut atlanır ve diğerleri
    çalışmaya devam eder (ör. sahnede çevrimdışı bir lamba varsa).
    """

    def __init__(self, name: str, commands: Sequence[Command], best_effort: bool = False) -> None:
        self.name = name
        self._commands = list(commands)
        self._executed: list[Command] = []
        self.best_effort = best_effort
        self.failures: list[tuple[str, str]] = []

    @property
    def commands(self) -> tuple[Command, ...]:
        return tuple(self._commands)

    def execute(self) -> None:
        self._executed = []
        self.failures = []
        for command in self._commands:
            try:
                command.execute()
                self._executed.append(command)
            except Exception as exc:
                if self.best_effort:
                    self.failures.append((command.description, str(exc)))
                    continue
                for done in reversed(self._executed):
                    done.undo()
                self._executed = []
                raise
        for done in self._executed:  # yan etkiler dahil son durumu kaydet
            done.snapshot()

    def check_undo(self) -> None:
        for command in self._executed:
            command.check_undo()

    def snapshot(self) -> None:
        for command in self._executed:
            command.snapshot()

    def undo(self) -> None:
        for command in reversed(self._executed):
            command.undo()

    @property
    def description(self) -> str:
        return f"Makro '{self.name}' ({len(self._commands)} işlem)"
