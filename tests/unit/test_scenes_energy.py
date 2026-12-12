import pytest

from smarthome.application.commands import CommandInvoker
from smarthome.application.energy import EnergyManager, EnergyStrategy
from smarthome.application.scenes import SceneService
from smarthome.application.scenes.scene import default_scenes
from smarthome.domain.events import EnergyModeChanged, SceneActivated
from smarthome.domain.exceptions import (
    DeviceNotFoundError,
    InvalidValueError,
    SceneNotFoundError,
)
from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore


@pytest.fixture
def scenes(env):
    return SceneService(InMemoryKeyValueStore(), env.devices, CommandInvoker(), env.bus)


class TestSceneBuilder:
    def test_fluent_build(self, env, scenes):
        scene = (
            scenes.builder("Film Gecesi")
            .icon("🎬")
            .dim_lights_in_room("salon", 15)
            .set("plug-tv", "power", True)
            .build()
        )
        assert scene.icon == "🎬"
        assert {(a.device_id, a.attribute) for a in scene.actions} == {
            ("light-salon", "brightness"),
            ("plug-tv", "power"),
        }

    def test_last_setting_wins(self, scenes):
        scene = scenes.builder("x").set("light-salon", "power", True).set("light-salon", "power", False).build()
        assert len(scene.actions) == 1 and scene.actions[0].value is False

    def test_validation(self, scenes):
        with pytest.raises(InvalidValueError):
            scenes.builder("boş").build()
        with pytest.raises(InvalidValueError):
            scenes.builder("  ").set("light-salon", "power", True).build()
        with pytest.raises(InvalidValueError):
            scenes.builder("x").set("light-salon", "brightness", 500).build()
        with pytest.raises(InvalidValueError):
            scenes.builder("x").set("thermo", "current_temperature", 30).build()
        with pytest.raises(DeviceNotFoundError):
            scenes.builder("x").set("ghost", "power", True).build()

    def test_bulk_helpers(self, scenes):
        scene = scenes.builder("Gece").turn_off_all_lights().lock_all_doors().set_temperature(19).build()
        assert len(scene.actions) == 3 + 1 + 1


class TestSceneService:
    def test_activate_and_undo(self, env, scenes):
        scene = scenes.save(scenes.builder("Hepsi Açık").turn_on_all_lights().build())
        scenes.activate(scene.id)
        assert all(d.get("power") for d in env.devices.list(device_type="light"))
        assert any(isinstance(e, SceneActivated) for e in env.events)
        scenes._invoker.undo()
        assert not any(d.get("power") for d in env.devices.list(device_type="light"))

    def test_offline_device_does_not_break_scene(self, env, scenes):
        scene = scenes.save(scenes.builder("Hepsi Açık").turn_on_all_lights().build())
        env.devices.set_online("light-mutfak", False)
        macro = scenes.activate(scene.id)
        assert len(macro.failures) == 1
        assert env.devices.get("light-salon").get("power")

    def test_prototype_clone(self, scenes):
        original = scenes.save(scenes.builder("A").turn_on_all_lights().build())
        copy = scenes.duplicate(original.id, "A kopya")
        assert copy.id != original.id and copy.name == "A kopya"
        assert copy.actions == original.actions
        assert len(scenes.list()) == 2

    def test_crud_errors(self, scenes):
        with pytest.raises(SceneNotFoundError):
            scenes.get("yok")
        with pytest.raises(SceneNotFoundError):
            scenes.delete("yok")

    def test_default_scenes(self, scenes):
        created = default_scenes(scenes)
        assert {s.id for s in created} == {"good-night", "good-morning", "movie-night"}
        movie = scenes.get("movie-night")
        assert any(a.device_id == "plug-tv" for a in movie.actions)


class TestEnergy:
    @pytest.fixture
    def manager(self, env):
        return EnergyManager(env.devices, CommandInvoker(), env.bus, tariff_per_kwh=2.0)

    def test_strategies_listed(self, manager):
        keys = [s["key"] for s in manager.strategies()]
        assert keys == ["comfort", "eco", "away", "night"]
        assert manager.current_mode == "comfort"

    def test_eco_caps_brightness_and_sets_thermostat(self, env, manager):
        env.devices.set_attribute("light-salon", "brightness", 100)
        env.devices.set_attribute("light-salon", "power", True)
        manager.apply("eco")
        assert env.devices.get("light-salon").get("brightness") == 60
        assert env.devices.get("light-mutfak").get("power") is False  # kapalı ışığa dokunulmaz
        assert env.devices.get("thermo").get("mode") == "eco"
        assert any(isinstance(e, EnergyModeChanged) for e in env.events)

    def test_away_is_undoable(self, env, manager):
        env.devices.set_attribute("lock-front", "locked", False)
        env.devices.set_attribute("plug-tv", "power", True)
        manager.apply("away")
        assert env.devices.get("lock-front").get("locked") is True
        assert env.devices.get("plug-tv").get("power") is False
        manager._invoker.undo()
        assert env.devices.get("lock-front").get("locked") is False
        assert env.devices.get("plug-tv").get("power") is True

    def test_night_and_comfort(self, env, manager):
        env.devices.set_attribute("light-yatak", "power", True)
        manager.apply("night")
        assert env.devices.get("light-yatak").get("power") is False
        assert env.devices.get("thermo").get("target_temperature") == 19.0
        manager.apply("comfort")
        assert env.devices.get("thermo").get("target_temperature") == 22.0

    def test_unknown_mode(self, manager):
        with pytest.raises(InvalidValueError):
            manager.apply("turbo")

    def test_custom_strategy_open_closed(self, env, manager):
        class Party(EnergyStrategy):
            key, label, description = "party", "Parti", "Tüm ışıklar açık"

            def plan(self, devices, service):
                return self._collect(
                    *[self._set(service, d, "power", True) for d in devices if d.type.value == "light"]
                )

        manager.register(Party())
        manager.apply("party")
        assert all(d.get("power") for d in env.devices.list(device_type="light"))

    def test_report_and_sampling(self, env, manager):
        env.devices.set_attribute("thermo", "mode", "off")
        env.devices.get("plug-tv").update_load(1000)
        env.devices.set_attribute("plug-tv", "power", True)
        report = manager.report()
        assert report["total_watts"] >= 1000
        assert report["top_consumers"][0]["id"] == "plug-tv"
        assert report["by_room"]["salon"] >= 1000
        assert report["estimated_daily_cost"] == pytest.approx(report["estimated_daily_kwh"] * 2.0, abs=0.01)
        manager.sample()
        assert len(manager.history()) == 1
