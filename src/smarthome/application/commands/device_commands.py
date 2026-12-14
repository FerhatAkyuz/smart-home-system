"""Somut cihaz komutları ve MacroCommand (Composite + Command)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from smarthome.application.commands.base import Command
from smarthome.application.devices import DeviceService
from smarthome.domain.exceptions import UndoConflictError


class SetAttributeCommand(Command):
    """Bir cihazın bir özniteliğini değiştirir ve **yan etkileriyle birlikte** geri alır.

    v1.1'de yalnızca hedef özniteliğin eski değeri saklanıyordu. Hypothesis
    özellik testleri bunun yetmediğini gösterdi: parlaklığı 0 yapmak ışığı da
    kapatıyor (cihaz kancası), geri alma ise yalnızca parlaklığı geri
    getirdiği için ışık yanlış durumda kalıyordu.

    Artık komut çalışmadan önce ve sonra cihazın yazılabilir durumunun
    anlık görüntüsünü alır (Memento). Değişen *her* öznitelik kaydedilir;
    geri alma bunları sabit nokta yöntemiyle geri yükler ve dokunmadığı
    öznitelikleri geri alma anındaki değerlerinde tutar.
    """

    def __init__(
        self, devices: DeviceService, device_id: str, attribute: str, value: Any, expected_version: int | None = None
    ) -> None:
        self._devices = devices
        self._expected_version = expected_version  # yalnızca ilk çalıştırmada denetlenir
        self.device_id = device_id
        self.attribute = attribute
        self.value = value
        self._before: dict[str, Any] = {}  # değişen özniteliklerin önceki değerleri (memento)
        self._after: dict[str, Any] = {}  # aynı özniteliklerin komut sonrası değerleri
        self._executed = False

    def execute(self) -> None:
        before = self._devices.writable_state(self.device_id)
        self._devices.set_attribute(self.device_id, self.attribute, self.value, expected_version=self._expected_version)
        self._expected_version = None  # redo, kullanıcının kendi işlemidir; tekrar denetlenmez
        after = self._devices.writable_state(self.device_id)
        self._before = {k: before[k] for k in after if after[k] != before[k]}
        self._executed = True
        self.snapshot()

    def snapshot(self) -> None:
        current = self._devices.writable_state(self.device_id)
        self._after = {k: current[k] for k in self._before}

    def check_undo(self) -> None:
        if not self._executed:
            return
        current = self._devices.writable_state(self.device_id)
        for key, applied in self._after.items():
            if current[key] != applied:
                raise UndoConflictError(
                    f"{self.device_id}.{key} bu arada değişti ({applied!r} → {current[key]!r}); "
                    "geri alma başkasının değişikliğini ezeceği için iptal edildi"
                )

    def undo(self) -> None:
        if not self._before:
            return
        target = self._devices.writable_state(self.device_id)  # dokunulmayanlar şimdiki halinde kalsın
        target.update(self._before)
        self._devices.restore_state(self.device_id, target)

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
