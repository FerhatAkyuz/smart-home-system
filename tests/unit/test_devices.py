import pytest

from smarthome.domain.devices import (
    Blinds,
    Camera,
    Capability,
    DoorLock,
    Light,
    MotionSensor,
    SmartPlug,
    TemperatureSensor,
    Thermostat,
)
from smarthome.domain.events import DeviceConnectivityChanged, DeviceStateChanged, SensorReported
from smarthome.domain.exceptions import (
    DeviceOfflineError,
    InvalidAttributeError,
    InvalidValueError,
    ReadOnlyAttributeError,
)


class TestLight:
    def test_defaults(self):
        light = Light("Salon Lambası", room_id="living")
        assert light.get("power") is False
        assert light.get("brightness") == 100
        assert light.has_capability(Capability.DIMMABLE)

    def test_turn_on_records_event_and_returns_old_value(self):
        light = Light("L")
        old = light.turn_on()
        assert old is False
        assert light.is_on
        events = light.pull_events()
        assert len(events) == 1
        assert isinstance(events[0], DeviceStateChanged)
        assert events[0].attribute == "power" and events[0].new_value is True
        assert light.pull_events() == []  # olaylar bir kez çekilir

    def test_same_value_does_not_emit_event(self):
        light = Light("L")
        light.turn_off()
        assert light.pull_events() == []

    def test_brightness_zero_turns_off_and_positive_turns_on(self):
        light = Light("L")
        light.set_attribute("brightness", 40)
        assert light.is_on
        light.set_attribute("brightness", 0)
        assert not light.is_on

    @pytest.mark.parametrize("value", [-1, 101, "50", True])
    def test_invalid_brightness(self, value):
        with pytest.raises(InvalidValueError):
            Light("L").set_attribute("brightness", value)

    def test_color_validation(self):
        light = Light("L")
        light.set_attribute("color", "#FF8800")
        assert light.get("color") == "#FF8800"
        with pytest.raises(InvalidValueError):
            light.set_attribute("color", "kırmızı")

    def test_unknown_attribute(self):
        with pytest.raises(InvalidAttributeError):
            Light("L").set_attribute("volume", 3)
        with pytest.raises(InvalidAttributeError):
            Light("L").get("volume")

    def test_offline_device_rejects_commands(self):
        light = Light("L")
        light.set_online(False)
        assert isinstance(light.pull_events()[0], DeviceConnectivityChanged)
        with pytest.raises(DeviceOfflineError):
            light.turn_on()
        assert light.power_consumption_watts() == 0.0

    def test_power_consumption_scales_with_brightness(self):
        light = Light("L")
        assert light.power_consumption_watts() == 0.3
        light.set_attribute("brightness", 50)
        assert light.power_consumption_watts() == pytest.approx(4.5)

    def test_toggle(self):
        light = Light("L")
        light.toggle()
        assert light.is_on
        light.toggle()
        assert not light.is_on


class TestThermostat:
    def test_current_temperature_is_read_only(self):
        t = Thermostat("T")
        with pytest.raises(ReadOnlyAttributeError):
            t.set_attribute("current_temperature", 25)

    def test_target_range(self):
        t = Thermostat("T")
        t.set_attribute("target_temperature", 22.5)
        assert t.get("target_temperature") == 22.5
        with pytest.raises(InvalidValueError):
            t.set_attribute("target_temperature", 40)

    def test_mode_choices(self):
        with pytest.raises(InvalidValueError):
            Thermostat("T").set_attribute("mode", "turbo")

    def test_activity_and_power(self):
        t = Thermostat("T")
        t.update_current_temperature(18)
        t.set_attribute("mode", "heat")
        t.set_attribute("target_temperature", 22)
        assert t.is_active
        assert t.power_consumption_watts() == 1500.0
        t.set_attribute("mode", "eco")
        assert t.power_consumption_watts() == pytest.approx(900.0)
        t.set_attribute("mode", "cool")
        assert not t.is_active
        t.set_attribute("mode", "off")
        assert t.power_consumption_watts() == 1.0


    def test_hysteresis_prevents_flapping(self):
        t = Thermostat("T")
        t.update_current_temperature(21)
        t.set_attribute("mode", "heat")
        t.set_attribute("target_temperature", 21)
        t.update_current_temperature(20.6)
        assert not t.is_active and t.hvac_action == "idle"  # ölü bant içinde
        t.update_current_temperature(20.4)
        assert t.is_active and t.hvac_action == "heating"
        t.update_current_temperature(20.9)
        assert t.is_active  # hedefe ulaşana kadar devam eder
        t.update_current_temperature(21.0)
        assert not t.is_active
        t.set_attribute("mode", "cool")
        t.update_current_temperature(22)
        assert t.hvac_action == "cooling"
        assert t.to_dict()["hvac_action"] == "cooling"


class TestDoorLock:
    def test_lock_unlock(self):
        lock = DoorLock("Ön Kapı")
        assert lock.get("locked")
        lock.unlock()
        assert not lock.get("locked")
        lock.lock()
        assert lock.get("locked")

    def test_dead_battery_blocks_operation(self):
        lock = DoorLock("Ön Kapı")
        lock.update_battery(0)
        with pytest.raises(InvalidValueError):
            lock.unlock()


class TestSmartPlugCameraBlinds:
    def test_plug_power_reporting(self):
        plug = SmartPlug("Kettle")
        plug.update_load(2000)
        assert plug.power_consumption_watts() == 0.4  # kapalıyken bekleme
        plug.turn_on()
        assert plug.power_consumption_watts() == 2000

    def test_camera_cannot_record_when_off_and_stops_recording_when_turned_off(self):
        cam = Camera("Bahçe")
        cam.set_attribute("recording", True)
        cam.turn_off()
        assert cam.get("recording") is False
        with pytest.raises(InvalidValueError):
            cam.set_attribute("recording", True)

    def test_blinds(self):
        b = Blinds("Panjur")
        b.open()
        assert b.get("position") == 100
        b.close()
        assert b.get("position") == 0


class TestSensors:
    def test_sensor_attributes_are_read_only_but_reportable(self):
        s = MotionSensor("Koridor")
        with pytest.raises(ReadOnlyAttributeError):
            s.set_attribute("motion", True)
        s.report("motion", True)
        assert s.get("motion") is True
        ev = s.pull_events()[0]
        assert isinstance(ev, SensorReported) and ev.value is True

    def test_temperature_sensor_range(self):
        s = TemperatureSensor("Dış")
        s.report("temperature", 23.4)
        with pytest.raises(InvalidValueError):
            s.report("temperature", 200)

    def test_to_dict(self):
        d = TemperatureSensor("Dış", room_id="garden", device_id="t1").to_dict()
        assert d["id"] == "t1" and d["type"] == "temperature_sensor"
        assert d["capabilities"] == ["sensing"]
        assert "temperature" in d["state"]
