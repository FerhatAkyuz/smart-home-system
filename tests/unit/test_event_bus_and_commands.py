import pytest

from smarthome.application.commands import (
    CommandInvoker,
    LoggingCommand,
    MacroCommand,
    RetryCommand,
    SetAttributeCommand,
    turn_off,
    turn_on,
)
from smarthome.application.commands.base import Command
from smarthome.application.event_bus import EventBus
from smarthome.domain.devices import Light
from smarthome.domain.events import DeviceRegistered, DeviceStateChanged, SecurityModeChanged
from smarthome.domain.exceptions import (
    DeviceNotFoundError,
    InvalidValueError,
    NothingToRedoError,
    NothingToUndoError,
    RoomNotFoundError,
    UndoConflictError,
)


class TestEventBus:
    def test_topic_and_wildcard_subscription(self):
        bus = EventBus()
        topic, wild = [], []
        bus.subscribe(SecurityModeChanged.TOPIC, topic.append)
        bus.subscribe("*", wild.append)
        bus.publish(SecurityModeChanged(old_mode="a", new_mode="b"))
        bus.publish(DeviceRegistered(device_id="x", device_type="light", room_id=None))
        assert len(topic) == 1 and len(wild) == 2

    def test_unsubscribe(self):
        bus = EventBus()
        got = []
        unsub = bus.subscribe("*", got.append)
        assert bus.subscriber_count() == 1
        unsub()
        bus.publish(SecurityModeChanged(old_mode="a", new_mode="b"))
        assert got == [] and bus.subscriber_count("*") == 0

    def test_failing_handler_is_isolated(self):
        bus = EventBus()
        got = []

        def boom(_):
            raise RuntimeError("x")

        bus.subscribe("*", boom)
        bus.subscribe("*", got.append)
        bus.publish(SecurityModeChanged(old_mode="a", new_mode="b"))
        assert len(got) == 1 and len(bus.errors) == 1

    def test_nested_publish_is_queued_in_order(self):
        bus = EventBus()
        order = []

        def first(e):
            order.append(("h", e.new_mode))
            if e.new_mode == "1":
                bus.publish(SecurityModeChanged(old_mode="1", new_mode="2"))
                order.append(("after-nested-publish", None))

        bus.subscribe(SecurityModeChanged.TOPIC, first)
        bus.publish(SecurityModeChanged(old_mode="0", new_mode="1"))
        # İç içe olay, mevcut işleyici bitmeden İŞLENMEZ (kuyruk)
        assert order == [("h", "1"), ("after-nested-publish", None), ("h", "2")]

    def test_cascade_limit_breaks_infinite_loops(self):
        bus = EventBus(max_cascade=20)
        bus.subscribe("*", lambda e: bus.publish(SecurityModeChanged(old_mode="x", new_mode="y")))
        bus.publish(SecurityModeChanged(old_mode="a", new_mode="b"))
        assert bus.published_count == 20


class TestDeviceService:
    def test_set_attribute_publishes_event(self, env):
        env.devices.set_attribute("light-salon", "power", True)
        assert isinstance(env.events[-1], DeviceStateChanged)

    def test_unknown_device(self, env):
        with pytest.raises(DeviceNotFoundError):
            env.devices.get("nope")
        with pytest.raises(DeviceNotFoundError):
            env.devices.remove("nope")

    def test_filters(self, env):
        assert len(env.devices.list(room_id="salon")) == 7
        assert len(env.devices.list(device_type="light")) == 3

    def test_register_requires_existing_room(self, env):
        with pytest.raises(RoomNotFoundError):
            env.devices.register(Light("X", room_id="garaj"))

    def test_report_only_for_sensors(self, env):
        env.devices.report("motion-salon", "motion", True)
        with pytest.raises(InvalidValueError):
            env.devices.report("light-salon", "power", True)

    def test_rename_and_move(self, env):
        d = env.devices.rename("light-salon", "Büyük Avize", room_id="mutfak")
        assert d.name == "Büyük Avize" and d.room_id == "mutfak"
        with pytest.raises(RoomNotFoundError):
            env.devices.rename("light-salon", "x", room_id="garaj")

    def test_room_service(self, env):
        r = env.rooms.create("Salon")  # çakışma -> salon-2
        assert r.id == "salon-2"
        env.rooms.delete("mutfak")
        assert env.devices.get("light-mutfak").room_id is None
        with pytest.raises(RoomNotFoundError):
            env.rooms.get("mutfak")


class TestCommands:
    def test_execute_undo_redo(self, env):
        inv = CommandInvoker()
        inv.execute(turn_on(env.devices, "light-salon"), actor="ferhat")
        assert env.devices.get("light-salon").get("power") is True
        inv.undo("ferhat")
        assert env.devices.get("light-salon").get("power") is False
        inv.redo("ferhat")
        assert env.devices.get("light-salon").get("power") is True
        assert inv.history()[0]["description"].startswith("YİNELE")

    def test_empty_stacks(self):
        inv = CommandInvoker()
        assert not inv.can_undo() and not inv.can_redo()
        with pytest.raises(NothingToUndoError):
            inv.undo()
        with pytest.raises(NothingToRedoError):
            inv.redo()

    def test_new_command_clears_redo(self, env):
        inv = CommandInvoker()
        inv.execute(turn_on(env.devices, "light-salon"))
        inv.undo()
        inv.execute(turn_on(env.devices, "light-mutfak"))
        assert not inv.can_redo()

    def test_undo_restores_exact_previous_value(self, env):
        inv = CommandInvoker()
        inv.execute(SetAttributeCommand(env.devices, "light-salon", "brightness", 30))
        inv.execute(SetAttributeCommand(env.devices, "light-salon", "brightness", 80))
        inv.undo()
        assert env.devices.get("light-salon").get("brightness") == 30

    def test_macro_is_atomic(self, env):
        macro = MacroCommand(
            "bozuk",
            [
                turn_on(env.devices, "light-salon"),
                SetAttributeCommand(env.devices, "light-mutfak", "brightness", 500),  # geçersiz
            ],
        )
        with pytest.raises(InvalidValueError):
            macro.execute()
        assert env.devices.get("light-salon").get("power") is False  # telafi edildi

    def test_macro_best_effort(self, env):
        env.devices.set_online("light-mutfak", False)
        macro = MacroCommand(
            "iyi niyet",
            [
                turn_on(env.devices, "light-salon"),
                turn_on(env.devices, "light-mutfak"),
                turn_on(env.devices, "light-yatak"),
            ],
            best_effort=True,
        )
        macro.execute()
        assert len(macro.failures) == 1
        assert env.devices.get("light-yatak").get("power") is True
        macro.undo()
        assert env.devices.get("light-salon").get("power") is False
        assert "3 işlem" in macro.description and len(macro.commands) == 3

    def test_undo_is_per_user(self, env):
        inv = CommandInvoker()
        inv.execute(turn_on(env.devices, "light-salon"), actor="admin")
        with pytest.raises(NothingToUndoError):
            inv.undo("misafir")  # misafir yöneticinin işlemini geri alamaz
        inv.execute(turn_on(env.devices, "light-mutfak"), actor="misafir")
        inv.undo("misafir")
        assert env.devices.get("light-salon").get("power") is True
        assert env.devices.get("light-mutfak").get("power") is False
        assert inv.can_undo("admin") and not inv.can_undo("misafir") and inv.can_redo("misafir")
        assert [h["actor"] for h in inv.history(actor="admin")] == ["admin"]

    def test_undo_conflict_is_detected(self, env):
        inv = CommandInvoker()
        inv.execute(SetAttributeCommand(env.devices, "light-salon", "brightness", 30), actor="a")
        env.devices.set_attribute("light-salon", "brightness", 90)  # başkası / bir kural değiştirdi
        with pytest.raises(UndoConflictError):
            inv.undo("a")
        assert env.devices.get("light-salon").get("brightness") == 90  # ezilmedi
        assert inv.can_undo("a")  # yığın bozulmadı
        assert inv.discard("a") == 1 and not inv.can_undo("a")

    def test_macro_conflict_and_side_effect_snapshot(self, env):
        inv = CommandInvoker()
        # Aynı makroda power=False sonra brightness=80 → Light kancası ışığı yeniden açar.
        macro = MacroCommand(
            "yan etki",
            [
                SetAttributeCommand(env.devices, "light-salon", "power", False),
                SetAttributeCommand(env.devices, "light-salon", "brightness", 80),
            ],
        )
        inv.execute(macro, actor="a")
        inv.undo("a")  # kendi yan etkisi çakışma sayılmaz
        inv.redo("a")
        env.devices.set_attribute("light-salon", "brightness", 10)
        with pytest.raises(UndoConflictError):
            inv.undo("a")

    def test_logging_decorator(self, env):
        lines = []
        cmd = LoggingCommand(turn_off(env.devices, "light-salon"), sink=lines.append)
        cmd.execute()
        cmd.undo()
        assert lines[0].startswith("OK") and lines[1].startswith("UNDO")
        bad = LoggingCommand(SetAttributeCommand(env.devices, "light-salon", "brightness", -5), sink=lines.append)
        with pytest.raises(InvalidValueError):
            bad.execute()
        assert lines[-1].startswith("HATA")

    def test_retry_decorator(self):
        class Flaky(Command):
            def __init__(self, fails):
                self.fails = fails
                self.done = False

            def execute(self):
                if self.fails:
                    self.fails -= 1
                    raise ConnectionError("ağ")
                self.done = True

            def undo(self):
                self.done = False

            description = "flaky"

        ok = RetryCommand(Flaky(2), attempts=3)
        ok.execute()
        assert ok.tries == 3 and ok._inner.done
        bad = RetryCommand(Flaky(5), attempts=2)
        with pytest.raises(ConnectionError):
            bad.execute()
        assert bad.undoable
