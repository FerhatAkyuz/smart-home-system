from datetime import datetime

import pytest

from smarthome.domain.devices import Light
from smarthome.domain.exceptions import UnknownDeviceTypeError
from smarthome.domain.home import Room
from smarthome.domain.users import Role, User
from smarthome.infrastructure.config import Settings, SettingsData
from smarthome.infrastructure.container import build_container
from smarthome.infrastructure.factory import default_factory
from smarthome.infrastructure.persistence.sqlite import (
    SQLiteDatabase,
    SQLiteDeviceRepository,
    SQLiteKeyValueStore,
    SQLiteRoomRepository,
    SQLiteUserRepository,
)
from smarthome.infrastructure.vendors.lumi import LumiBulbSDK, LumiLightAdapter
from smarthome.infrastructure.vendors.thermoco import (
    ThermoCoThermostatAdapter,
    c_to_f,
    f_to_c,
)


class TestFactory:
    def test_creates_generic_and_vendor_classes(self):
        f = default_factory()
        assert type(f.create("light", "L")) is Light
        assert isinstance(f.create("light", "L", vendor="lumi"), LumiLightAdapter)
        assert isinstance(f.create("thermostat", "T", vendor="thermoco"), ThermoCoThermostatAdapter)

    def test_unknown(self):
        f = default_factory()
        with pytest.raises(UnknownDeviceTypeError):
            f.create("toaster", "x")
        with pytest.raises(UnknownDeviceTypeError):
            f.create("camera", "x", vendor="lumi")

    def test_record_round_trip(self):
        f = default_factory()
        light = f.create("light", "L", room_id="salon", vendor="lumi", device_id="l1")
        light.set_attribute("brightness", 42)
        light.set_online(False)
        clone = f.from_record(f.to_record(light))
        assert isinstance(clone, LumiLightAdapter)
        assert clone.state == light.state and clone.online is False and clone.room_id == "salon"

    def test_catalog(self):
        cat = default_factory().catalog()
        assert {"type": "light", "vendor": "lumi"}.items() <= cat[[c["vendor"] for c in cat].index("lumi")].items()
        assert len(cat) == 12


class TestAdapters:
    def test_lumi_translates_to_vendor_protocol(self):
        sdk = LumiBulbSDK("SN1")
        light = LumiLightAdapter("Avize", sdk=sdk)
        light.turn_on()
        light.set_attribute("brightness", 50)
        light.set_attribute("color", "#FF8000")
        assert sdk.on == 1 and sdk.luminance == 127 and sdk.rgb == (255, 128, 0)
        light.set_attribute("brightness", 0)  # Light davranışı korunur → kapanır
        assert sdk.on == 0
        assert light.vendor == "lumi"

    def test_thermoco_converts_units(self):
        t = ThermoCoThermostatAdapter("T")
        t.set_attribute("target_temperature", 25.0)
        t.set_attribute("mode", "heat")
        assert t.client.setpoint_f == 77.0 and t.client.mode == "HEAT"
        t.client.ambient_f = 50.0
        t.refresh_from_cloud()
        assert t.get("current_temperature") == 10.0
        assert c_to_f(0) == 32.0 and f_to_c(212) == 100.0


class TestSQLite:
    def test_repositories_persist_across_connections(self, tmp_path):
        path = tmp_path / "home.db"
        f = default_factory()
        db = SQLiteDatabase(path)
        assert db.is_empty()
        rooms, devices = SQLiteRoomRepository(db), SQLiteDeviceRepository(db, f)
        rooms.save(Room.create("Salon"))
        t = f.create("thermostat", "T", room_id="salon", vendor="thermoco", device_id="t1")
        t.set_attribute("target_temperature", 23.5)
        devices.save(t)
        users, kv = SQLiteUserRepository(db), SQLiteKeyValueStore(db)
        users.save(User.create("u1", "Ferhat", Role.ADMIN, token="tok")[0])
        kv.put("rules", "r1", {"name": "kural", "ç": "ü"})
        db.close()

        db2 = SQLiteDatabase(path)
        assert not db2.is_empty()
        devices2 = SQLiteDeviceRepository(db2, f)
        loaded = devices2.get("t1")
        assert isinstance(loaded, ThermoCoThermostatAdapter) and loaded.get("target_temperature") == 23.5
        assert devices2.get("t1") is loaded  # Identity Map
        assert devices2.by_room("salon") == [loaded]
        assert SQLiteRoomRepository(db2).get("salon").name == "Salon"
        assert SQLiteUserRepository(db2).by_token("tok").role == Role.ADMIN
        assert SQLiteKeyValueStore(db2).get("rules", "r1")["ç"] == "ü"

    def test_delete_and_missing(self):
        db = SQLiteDatabase()
        rooms, users, kv = SQLiteRoomRepository(db), SQLiteUserRepository(db), SQLiteKeyValueStore(db)
        devices = SQLiteDeviceRepository(db, default_factory())
        rooms.save(Room.create("Mutfak"))
        rooms.save(Room("mutfak", "Mutfak 2", "1. Kat", "🍳"))  # upsert
        assert rooms.get("mutfak").floor == "1. Kat" and len(rooms.list()) == 1
        devices.save(Light("L", room_id="mutfak", device_id="l"))
        assert rooms.delete("mutfak") and rooms.get("mutfak") is None
        assert devices.delete("l") and not devices.delete("l")
        users.save(User.create("u", "x", Role.GUEST, token="t")[0])
        assert users.get("u").name == "x" and users.list()
        assert users.delete("u") and users.get("u") is None and users.by_token("t") is None
        kv.put("n", "k", {"a": 1})
        kv.put("n", "k", {"a": 2})
        assert kv.all("n") == {"k": {"a": 2}}
        assert kv.remove("n", "k") and kv.get("n", "k") is None


class TestSettingsSingleton:
    def test_single_instance_and_override(self, monkeypatch):
        Settings.reset()
        monkeypatch.setenv("SMARTHOME_TARIFF", "3.5")
        monkeypatch.setenv("SMARTHOME_SIMULATION", "false")
        a, b = Settings(), Settings()
        assert a is b
        assert a.tariff_per_kwh == 3.5 and a.simulation is False
        a.override(home_name="Yazlık")
        assert Settings().home_name == "Yazlık"
        with pytest.raises(AttributeError):
            a.override(color="red")
        Settings.reset()
        assert Settings() is not a


class TestSimulator:
    def test_ticks_change_world(self):
        clock = {"now": datetime(2026, 12, 13, 21, 59)}
        c = build_container(SettingsData(), clock=lambda: clock["now"], simulator_seed=42)
        c.simulator.motion_probability = 1.0
        c.devices.set_attribute("thermo-salon", "mode", "heat")
        c.devices.set_attribute("thermo-salon", "target_temperature", 30)
        before = c.devices.get("temp-salon").get("temperature")
        ticks = []
        c.bus.subscribe("clock.ticked", ticks.append)
        for _ in range(5):
            c.simulator.tick()
        assert ticks == []  # saat artık simülatöre bağlı değil (Scheduler'ın işi)
        c.tick()
        clock["now"] = datetime(2026, 12, 13, 22, 0)
        c.simulator.tick()
        c.tick()
        c.tick()  # aynı dakika → tekrar yayınlanmaz
        assert c.devices.get("temp-salon").get("temperature") > before
        assert c.devices.get("thermo-salon").get("current_temperature") == c.devices.get("temp-salon").get(
            "temperature"
        )
        assert [t.hhmm for t in ticks] == ["21:59", "22:00"]
        assert len(c.energy.history()) == 1  # örnekleme artık kalp atışında (5 sn'de bir)
        assert c.devices.get("plug-tv").get("load_watts") > 0

    def test_offline_devices_are_skipped(self):
        c = build_container(SettingsData(), simulator_seed=1)
        for d in c.devices.list():
            c.devices.set_online(d.id, False)
        c.simulator.tick()  # hata fırlatmamalı
        c.tick()
        assert c.energy.history()[-1]["watts"] == 0.0

    def test_battery_drain(self):
        c = build_container(SettingsData(), simulator_seed=1)
        c.simulator.ticks = 49
        c.simulator.tick()
        assert c.devices.get("lock-front").get("battery") == 99

    def test_container_with_sqlite_seeds_once(self, tmp_path):
        s = SettingsData(db_path=str(tmp_path / "x.db"))
        c1 = build_container(s)
        c1.facade.create_room("Garaj")
        c2 = build_container(s)  # tekrar seed edilmez, veriler korunur
        assert any(r["id"] == "garaj" for r in c2.facade.list_rooms())
        assert len(c2.facade.list_rules()) == len(c1.facade.list_rules())
