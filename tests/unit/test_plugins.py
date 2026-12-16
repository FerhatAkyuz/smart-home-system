"""Eklenti yükleyicisi: başarı, sürüm sözleşmesi, atomiklik, izolasyon ve güvenlik kuralları."""

from importlib.metadata import EntryPoint
from pathlib import Path

import pytest

from smarthome.domain.devices import DeviceKind, DeviceType
from smarthome.domain.exceptions import UnknownDeviceTypeError
from smarthome.infrastructure.factory import default_factory
from smarthome.infrastructure.plugins import load_plugins

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "plugins" / "smarthome-air-purifier"
BAD = "tests.plugins_fixtures.bad_plugins"


@pytest.fixture(autouse=True)
def example_on_path(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLE))


def _load(*specs, discovered=()):
    factory = default_factory()
    return factory, {p.target: p for p in load_plugins(factory, specs, discovered=discovered)}


def test_builtin_types_are_device_kinds():
    assert issubclass(DeviceType, DeviceKind) and DeviceType.LIGHT.value == "light"


def test_example_plugin_adds_a_working_device_type():
    factory, result = _load("smarthome_air_purifier:register")
    info = result["smarthome_air_purifier:register"]
    assert info.status == "ok" and info.device_types == ["air_purifier"] and info.version == "0.1.0"
    purifier = factory.create("air_purifier", "Salon Hava Temizleyici", room_id="salon")
    assert purifier.type.value == "air_purifier" and purifier.power_consumption_watts() == 0.5
    purifier.set_attribute("power", True)
    purifier.set_attribute("fan_speed", 3)
    assert purifier.power_consumption_watts() == 35.0
    record = factory.to_record(purifier)
    assert factory.from_record(record).get("fan_speed") == 3
    assert any(c["type"] == "air_purifier" for c in factory.catalog())


def test_entry_point_discovery():
    ep = EntryPoint(name="air_purifier", value="smarthome_air_purifier:register", group="smarthome.plugins")
    factory, result = _load(discovered=[ep])
    assert result["smarthome_air_purifier:register"].source == "entry_point"
    assert factory.is_registered("air_purifier")


def test_incompatible_api_version_is_not_loaded():
    _, result = _load("tests.plugins_fixtures.old_api_plugin:register")
    info = result["tests.plugins_fixtures.old_api_plugin:register"]
    assert info.status == "incompatible" and "0" in info.error


def test_registration_is_atomic():
    factory, result = _load(f"{BAD}:explodes_halfway")
    assert result[f"{BAD}:explodes_halfway"].status == "error"
    assert not factory.is_registered("water_leak")  # yarım kalan kayıt uygulanmadı


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        (f"{BAD}:overrides_builtin", "Yerleşik 'light'"),
        (f"{BAD}:registers_twice", "zaten kayıtlı"),
        (f"{BAD}:not_a_device", "Device alt sınıfı değil"),
        (f"{BAD}:not_callable", "çağrılabilir"),
        (f"{BAD}:missing", "AttributeError"),
        ("yok_boyle_modul:register", "ModuleNotFoundError"),
        ("bicimsiz", "modül:fonksiyon"),
    ],
)
def test_bad_plugins_are_isolated(spec, message):
    factory, result = _load(spec, "smarthome_air_purifier:register")
    bad = result[spec]
    assert bad.status == "error" and message in bad.error
    assert result["smarthome_air_purifier:register"].status == "ok"  # diğer eklentiler etkilenmez
    assert factory.create("light", "Avize").__class__.__name__ == "Light"  # çekirdek bozulmadı


def test_unknown_type_still_rejected():
    factory, _ = _load()
    with pytest.raises(UnknownDeviceTypeError):
        factory.create("air_purifier", "x")
