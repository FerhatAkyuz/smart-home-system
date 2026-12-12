import pytest

from smarthome.application.automation import RuleParseError
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container


@pytest.fixture
def c():
    return build_container(SettingsData(simulation=False))


def rule(actions, trigger=None, condition=None, name="Test"):
    return {"name": name, "trigger": trigger or {"time": "07:00"}, "condition": condition, "actions": actions}


SET = lambda d, a, v: {"type": "set", "device_id": d, "attribute": a, "value": v}


class TestReferenceValidation:
    @pytest.mark.parametrize(
        "bad, message",
        [
            (rule([SET("ghost", "power", True)]), "'ghost' cihazı bulunamadı"),
            (rule([SET("light-salon", "volume", 3)]), "'volume' yok"),
            (rule([SET("temp-salon", "temperature", 3)]), "salt-okunur"),
            (rule([SET("light-salon", "brightness", 500)]), "en fazla 100"),
            (rule([{"type": "scene", "scene_id": "yok"}]), "sahnesi bulunamadı"),
            (rule([{"type": "energy_mode", "mode": "turbo"}]), "enerji modu yok"),
            (
                rule([SET("light-salon", "power", True)], trigger={"event": "sensor.reported", "device_id": "ghost"}),
                "Tetikleyici",
            ),
            (
                rule(
                    [SET("light-salon", "power", True)],
                    trigger={"event": "sensor.reported", "device_id": "motion-salon", "attribute": "temperature"},
                ),
                "özniteliği yok",
            ),
            (
                rule(
                    [SET("light-salon", "power", True)],
                    condition={"not": {"device": "ghost", "attribute": "power", "value": True}},
                ),
                "Koşul",
            ),
            (
                rule(
                    [SET("light-salon", "power", True)],
                    condition={"any": [{"device": "light-salon", "attribute": "hue", "value": 1}]},
                ),
                "'hue'",
            ),
        ],
    )
    def test_invalid_references_rejected_at_save_time(self, c, bad, message):
        with pytest.raises(RuleParseError, match=message):
            c.facade.create_rule(bad)

    def test_valid_rule_passes(self, c):
        ok = rule(
            [
                SET("light-salon", "power", True),
                {"type": "scene", "scene_id": "good-night"},
                {"type": "energy_mode", "mode": "eco"},
            ],
            condition={"device": "temp-salon", "attribute": "temperature", "op": "<", "value": 18},
        )
        assert c.facade.create_rule(ok)["name"] == "Test"

    def test_update_is_validated_too(self, c):
        with pytest.raises(RuleParseError):
            c.facade.update_rule("night-entry-light", {"actions": [SET("ghost", "power", True)]})


class TestCycleDetection:
    def ping_pong(self, c):
        a = c.facade.create_rule(
            rule(
                [SET("light-banyo", "power", True)],
                name="A",
                trigger={"event": "device.state_changed", "device_id": "light-cocuk", "attribute": "power"},
            )
        )
        return a, rule(
            [SET("light-cocuk", "power", True)],
            name="B",
            trigger={"event": "device.state_changed", "device_id": "light-banyo"},
        )

    def test_two_rule_cycle_is_rejected(self, c):
        _, b = self.ping_pong(c)
        with pytest.raises(RuleParseError, match=r"sonsuz döngü.*(A → B → A|B → A → B)"):
            c.facade.create_rule(b)

    def test_disabled_rule_does_not_form_cycle_until_enabled(self, c):
        a, b = self.ping_pong(c)
        created = c.facade.create_rule({**b, "enabled": False})
        with pytest.raises(RuleParseError, match="sonsuz döngü"):
            c.facade.set_rule_enabled(created["id"], True)
        c.facade.set_rule_enabled(a["id"], False)
        c.facade.set_rule_enabled(created["id"], True)  # A kapalıyken sorun yok

    def test_self_loop_and_cycle_through_scene(self, c):
        with pytest.raises(RuleParseError, match="sonsuz döngü"):
            c.facade.create_rule(
                rule(
                    [SET("light-salon", "brightness", 50)],
                    name="Kendi",
                    trigger={"event": "device.state_changed", "device_id": "light-salon"},
                )
            )
        # Film gecesi sahnesi light-salon'u yazar → light-salon'u dinleyen ve sahneyi çağıran kural döngüdür
        with pytest.raises(RuleParseError, match="sonsuz döngü"):
            c.facade.create_rule(
                rule(
                    [{"type": "scene", "scene_id": "movie-night"}],
                    name="Sahne",
                    trigger={"event": "device.state_changed", "device_id": "light-salon", "attribute": "brightness"},
                )
            )

    def test_sensor_triggers_never_cycle_and_analysis(self, c):
        analysis = c.facade.rule_analysis()
        assert analysis["cycle"] is None
        z1 = c.facade.create_rule(
            rule(
                [SET("light-banyo", "power", True)],
                name="Zincir1",
                trigger={"event": "device.state_changed", "device_id": "light-cocuk"},
            )
        )
        z0 = c.facade.create_rule(rule([SET("light-cocuk", "power", True)], name="Zincir0"))
        result = c.facade.rule_analysis()
        sources = {e["from"] for e in result["edges"] if e["to"] == z1["id"]}
        # Zincir0 ve Panik sahnesini çağıran alarm kuralı light-cocuk'u yazar → zincir, döngü değil
        assert sources == {z0["id"], "alarm-panic"} and result["cycle"] is None
