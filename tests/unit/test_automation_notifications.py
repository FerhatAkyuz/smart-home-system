from datetime import datetime

import pytest

from smarthome.application.automation import (
    ActionExecutor,
    AttributeCondition,
    EventTrigger,
    RuleContext,
    RuleEngine,
    RuleParseError,
    RuleService,
    SecurityModeCondition,
    TimeTrigger,
    TimeWindowCondition,
    parse_condition,
    parse_trigger,
)
from smarthome.application.notifications import (
    ChannelHandler,
    InboxHandler,
    NotificationService,
    QuietHoursFilter,
    Severity,
    build_default_chain,
)
from smarthome.application.ports import NotificationChannel
from smarthome.domain.events import (
    AlarmTriggered,
    ClockTicked,
    DeviceConnectivityChanged,
    RuleFired,
    SecurityModeChanged,
    SensorReported,
)
from smarthome.domain.exceptions import RuleNotFoundError
from smarthome.infrastructure.persistence.memory import InMemoryKeyValueStore


def ctx(now="2026-12-13 23:30", mode="disarmed", state=None):
    state = state or {}
    return RuleContext(
        event=None, device_state=lambda d, a: state[(d, a)], security_mode=mode, now=datetime.fromisoformat(now)
    )


class TestSpecifications:
    def test_attribute_condition(self):
        c = AttributeCondition("t", "temperature", ">", 25)
        assert c.is_satisfied_by(ctx(state={("t", "temperature"): 27}))
        assert not c.is_satisfied_by(ctx(state={("t", "temperature"): 20}))
        assert not c.is_satisfied_by(ctx())  # cihaz yok → False
        with pytest.raises(ValueError):
            AttributeCondition("t", "x", "~", 1)

    def test_time_window_over_midnight(self):
        c = TimeWindowCondition("22:00", "06:00")
        assert c.is_satisfied_by(ctx("2026-12-13 23:30"))
        assert c.is_satisfied_by(ctx("2026-12-13 05:59"))
        assert not c.is_satisfied_by(ctx("2026-12-13 12:00"))
        day = TimeWindowCondition("09:00", "17:00")
        assert day.is_satisfied_by(ctx("2026-12-13 12:00"))

    def test_operator_composition(self):
        hot = AttributeCondition("t", "temperature", ">", 25)
        away = SecurityModeCondition("armed_away")
        combined = hot & ~away
        assert combined.is_satisfied_by(ctx(state={("t", "temperature"): 30}))
        assert not combined.is_satisfied_by(ctx(mode="armed_away", state={("t", "temperature"): 30}))
        either = hot | away
        assert either.is_satisfied_by(ctx(mode="armed_away", state={("t", "temperature"): 0}))

    def test_round_trip_parse(self):
        data = {
            "all": [
                {"time_between": ["22:00", "06:00"]},
                {"not": {"security_mode": ["armed_away", "armed_home"]}},
                {"any": [{"device": "t", "attribute": "temperature", "op": "<", "value": 18}]},
            ]
        }
        assert parse_condition(data).to_dict() == data

    @pytest.mark.parametrize(
        "bad",
        [
            {"all": []},
            {"time_between": ["25:00", "06:00"]},
            {"device": "x", "op": "~", "attribute": "a", "value": 1},
            {"device": "x"},
            {"what": 1},
            {"time_between": "22:00"},
        ],
    )
    def test_parse_errors(self, bad):
        with pytest.raises(RuleParseError):
            parse_condition(bad)

    def test_triggers(self):
        t = parse_trigger({"event": "sensor.reported", "device_id": "m", "attribute": "motion", "value": True})
        assert t.matches(
            SensorReported(device_id="m", device_type="motion_sensor", room_id=None, attribute="motion", value=True)
        )
        assert not t.matches(
            SensorReported(device_id="m", device_type="motion_sensor", room_id=None, attribute="motion", value=False)
        )
        above = EventTrigger("sensor.reported", attribute="temperature", above=26)
        assert above.matches(
            SensorReported(device_id="x", device_type="t", room_id=None, attribute="temperature", value=27.5)
        )
        assert not above.matches(
            SensorReported(device_id="x", device_type="t", room_id=None, attribute="temperature", value="sıcak")
        )
        tt = TimeTrigger("07:00", weekdays=(0, 1, 2, 3, 4))
        assert tt.matches(ClockTicked(hhmm="07:00", weekday=0))
        assert not tt.matches(ClockTicked(hhmm="07:00", weekday=6))
        assert parse_trigger({"time": "07:00", "weekdays": [5, 6]}).to_dict() == {"time": "07:00", "weekdays": [5, 6]}
        for bad in ({}, {"event": "x", "foo": 1}, {"time": "7"}, {"time": "07:00", "weekdays": [9]}, "x"):
            with pytest.raises(RuleParseError):
                parse_trigger(bad)


class TestRuleEngine:
    @pytest.fixture
    def setup(self, env):
        rules = RuleService(InMemoryKeyValueStore())
        executor = ActionExecutor()
        executor.register("set", lambda a, actor: env.devices.set_attribute(a["device_id"], a["attribute"], a["value"]))
        mode = {"value": "disarmed"}
        clock = {"now": datetime(2026, 12, 13, 23, 0)}
        engine = RuleEngine(
            rules,
            executor,
            env.bus,
            device_state=lambda d, a: env.devices.get(d).get(a),
            security_mode=lambda: mode["value"],
            clock=lambda: clock["now"],
        )
        engine.start()
        return rules, engine, mode, clock

    def motion_rule(self, **extra):
        return {
            "name": "Gece hareket ışığı",
            "trigger": {"event": "sensor.reported", "device_id": "motion-salon", "attribute": "motion", "value": True},
            "condition": {"all": [{"time_between": ["22:00", "06:00"]}, {"not": {"security_mode": "armed_away"}}]},
            "actions": [
                {"type": "set", "device_id": "light-salon", "attribute": "brightness", "value": 20},
                {"type": "set", "device_id": "light-salon", "attribute": "power", "value": True},
            ],
            **extra,
        }

    def test_rule_fires_when_trigger_and_condition_match(self, env, setup):
        rules, engine, *_ = setup
        rules.create(self.motion_rule())
        env.devices.report("motion-salon", "motion", True)
        light = env.devices.get("light-salon")
        assert light.get("brightness") == 20 and light.get("power")
        assert any(isinstance(e, RuleFired) for e in env.events)
        assert rules.list()[0].fire_count == 1 and engine.log[0]["errors"] == []

    def test_condition_blocks(self, env, setup):
        rules, _engine, mode, clock = setup
        rules.create(self.motion_rule())
        mode["value"] = "armed_away"
        env.devices.report("motion-salon", "motion", True)
        assert env.devices.get("light-salon").get("power") is False
        mode["value"] = "disarmed"
        clock["now"] = datetime(2026, 12, 13, 14, 0)
        env.devices.report("motion-salon", "motion", True)
        assert env.devices.get("light-salon").get("power") is False

    def test_disabled_rule_and_cooldown(self, env, setup):
        rules, _engine, _mode, clock = setup
        rule = rules.create(self.motion_rule(cooldown_seconds=300))
        env.devices.report("motion-salon", "motion", True)
        env.devices.set_attribute("light-salon", "power", False)
        env.devices.report("motion-salon", "motion", True)  # cooldown içinde
        assert env.devices.get("light-salon").get("power") is False
        clock["now"] = datetime(2026, 12, 13, 23, 10)
        rules.set_enabled(rule.id, False)
        env.devices.report("motion-salon", "motion", True)
        assert env.devices.get("light-salon").get("power") is False
        rules.set_enabled(rule.id, True)
        env.devices.report("motion-salon", "motion", True)
        assert env.devices.get("light-salon").get("power") is True

    def test_failed_action_is_logged_not_raised(self, env, setup):
        rules, engine, *_ = setup
        rules.create(
            {
                **self.motion_rule(),
                "actions": [{"type": "set", "device_id": "ghost", "attribute": "power", "value": True}],
            }
        )
        env.devices.report("motion-salon", "motion", True)
        assert engine.log[-1]["errors"]

    def test_run_now_update_delete(self, env, setup):
        rules, engine, *_ = setup
        rule = rules.create(self.motion_rule())
        engine.run_now(rule.id)
        assert env.devices.get("light-salon").get("brightness") == 20
        updated = rules.update(rule.id, {"name": "Yeni ad"})
        assert updated.name == "Yeni ad" and updated.fire_count == 1
        rules.delete(rule.id)
        with pytest.raises(RuleNotFoundError):
            rules.get(rule.id)
        with pytest.raises(RuleNotFoundError):
            rules.delete(rule.id)
        engine.stop()

    @pytest.mark.parametrize(
        "bad",
        [
            {"name": "", "trigger": {"time": "07:00"}, "actions": [{"type": "notify", "message": "x"}]},
            {"name": "x", "trigger": {"time": "07:00"}, "actions": []},
            {"name": "x", "trigger": {"time": "07:00"}, "actions": [{"type": "dance"}]},
            {"name": "x", "trigger": {"time": "07:00"}, "actions": [{"type": "set", "device_id": "a"}]},
            {
                "name": "x",
                "trigger": {"time": "07:00"},
                "actions": [{"type": "scene", "scene_id": "a"}],
                "cooldown_seconds": -1,
            },
        ],
    )
    def test_invalid_rules(self, setup, bad):
        rules, *_ = setup
        with pytest.raises(RuleParseError):
            rules.create(bad)

    def test_unsupported_action_type_at_runtime(self, env, setup):
        rules, engine, *_ = setup
        rule = rules.create(
            {"name": "x", "trigger": {"time": "07:00"}, "actions": [{"type": "notify", "message": "selam"}]}
        )
        env.bus.publish(ClockTicked(hhmm="07:00", weekday=1))
        assert "Desteklenmeyen" in engine.log[-1]["errors"][0]
        assert rules.get(rule.id).fire_count == 1


class FakeChannel(NotificationChannel):
    def __init__(self, name):
        self.name = name
        self.sent = []

    def send(self, title, message, severity):
        self.sent.append((title, severity))


class TestNotificationChain:
    @pytest.fixture
    def setup(self, env):
        push, email, sms = FakeChannel("push"), FakeChannel("email"), FakeChannel("sms")
        clock = {"now": datetime(2026, 12, 13, 12, 0)}
        inbox = InboxHandler()
        chain = build_default_chain(inbox, push, email, sms, QuietHoursFilter(clock=lambda: clock["now"]))
        return NotificationService(chain, inbox, env.bus), push, email, sms, clock

    def test_routing_by_severity(self, setup):
        svc, _push, _email, sms, _ = setup
        info = svc.notify("a", "b", "info")
        warn = svc.notify("a", "b", Severity.WARNING)
        crit = svc.notify("a", "b", "critical")
        assert info.delivered_via == ["inbox"]
        assert warn.delivered_via == ["inbox", "push", "email"]
        assert crit.delivered_via == ["inbox", "push", "email", "sms"]
        assert len(sms.sent) == 1

    def test_quiet_hours_stop_chain_for_low_severity(self, setup):
        svc, _push, _, _sms, clock = setup
        clock["now"] = datetime(2026, 12, 13, 2, 0)
        assert svc.notify("x", "y", "info").delivered_via == ["inbox"]
        assert svc.notify("x", "y", "critical").delivered_via[-1] == "sms"

    def test_quiet_hours_same_day_window(self):
        q = QuietHoursFilter("13:00", "14:00", clock=lambda: datetime(2026, 1, 1, 13, 30))
        assert q._quiet_now()

    def test_domain_events_become_notifications(self, env, setup):
        svc, _, _, sms, _ = setup
        env.bus.publish(AlarmTriggered(reason="Duman!"))
        env.bus.publish(DeviceConnectivityChanged(device_id="light-salon", online=False))
        env.bus.publish(DeviceConnectivityChanged(device_id="light-salon", online=True))
        env.bus.publish(SecurityModeChanged(old_mode="disarmed", new_mode="armed_away"))
        env.bus.publish(SecurityModeChanged(old_mode="armed_away", new_mode="triggered"))
        titles = [n["title"] for n in svc.inbox()]
        assert titles == ["Güvenlik modu", "Cihaz çevrimiçi", "Cihaz çevrimdışı", "🚨 ALARM"]
        assert sms.sent[0][0] == "🚨 ALARM"
        assert svc.unread_count() == 4
        assert svc.mark_all_read() == 4 and svc.inbox(unread_only=True) == []

    def test_chain_description(self, setup):
        svc, *_ = setup
        assert svc.chain_description() == [
            "InboxHandler",
            "QuietHoursFilter",
            "Channel(push)",
            "Channel(email)",
            "Channel(sms)",
        ]

    def test_channel_handler_threshold(self):
        ch = FakeChannel("x")
        h = ChannelHandler(ch, Severity.CRITICAL)
        h.handle(__import__("smarthome.application.notifications", fromlist=["Notification"]).Notification("t", "m"))
        assert ch.sent == []
