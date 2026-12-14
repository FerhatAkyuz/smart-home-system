from datetime import date, datetime, timedelta

import pytest

from smarthome.application.automation import RuleContext, RuleParseError, SunCondition, parse_condition, parse_trigger
from smarthome.application.event_bus import EventBus
from smarthome.application.scheduler import Scheduler
from smarthome.application.sun import SunService
from smarthome.domain.events import ClockTicked
from smarthome.domain.solar import sun_times_local, sun_times_utc
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

IST = (41.0082, 28.9784, timedelta(hours=3))


class TestSolarAlgorithm:
    @pytest.mark.parametrize(
        "day, lat, lon, offset, rise, set_",
        [
            # Kaynak: timeanddate.com (±2 dk tolerans)
            (date(2026, 12, 14), *IST, "08:21", "17:36"),
            (date(2026, 6, 21), *IST, "05:31", "20:39"),
            (date(2026, 3, 20), *IST, "07:08", "19:15"),
            (date(2026, 12, 14), 40.7128, -74.006, timedelta(hours=-5), "07:12", "16:29"),  # New York
        ],
    )
    def test_matches_reference_times(self, day, lat, lon, offset, rise, set_):
        t = sun_times_local(day, lat, lon, offset)

        def minutes(hhmm):
            h, m = map(int, hhmm.split(":"))
            return h * 60 + m

        assert abs(t.sunrise.hour * 60 + t.sunrise.minute - minutes(rise)) <= 2
        assert abs(t.sunset.hour * 60 + t.sunset.minute - minutes(set_)) <= 2

    def test_polar_day_and_night(self):
        tromso = (69.65, 18.96)
        assert sun_times_utc(date(2026, 6, 21), *tromso).polar == "day"
        winter = sun_times_utc(date(2026, 12, 21), *tromso)
        assert winter.polar == "night" and winter.is_dark(datetime(2026, 12, 21, 12, 0))
        assert not sun_times_utc(date(2026, 6, 21), *tromso).is_dark(datetime(2026, 6, 21, 0, 0))

    def test_invalid_coordinates(self):
        with pytest.raises(ValueError):
            sun_times_utc(date(2026, 1, 1), 95, 0)


class TestSunService:
    def test_is_dark_and_minutes(self):
        now = {"t": datetime(2026, 12, 14, 17, 6)}
        sun = SunService(*IST, clock=lambda: now["t"])
        assert not sun.is_dark()
        assert sun.minutes_from(now["t"])["sunset"] == -30  # gün batımından 30 dk önce
        now["t"] = datetime(2026, 12, 14, 18, 0)
        assert sun.is_dark()
        status = sun.status()
        assert status["sunrise"] == "08:21" and status["is_dark"] is True and status["polar"] is None

    def test_defaults_to_system_offset(self):
        assert SunService(41, 29).utc_offset == datetime.now().astimezone().utcoffset()


class TestSunRules:
    def test_parse_and_round_trip(self):
        t = parse_trigger({"sun": "sunset", "offset_minutes": -30, "weekdays": [5, 6]})
        assert t.to_dict() == {"sun": "sunset", "offset_minutes": -30, "weekdays": [5, 6]}
        assert parse_condition({"sun": "dark"}).to_dict() == {"sun": "dark"}
        for bad in (
            {"sun": "noon"},
            {"sun": "sunset", "offset_minutes": 900},
            {"sun": "sunset", "x": 1},
            {"sun": "sunset", "offset_minutes": True},
            {"sun": "sunset", "weekdays": [8]},
        ):
            with pytest.raises(RuleParseError):
                parse_trigger(bad)
        with pytest.raises(RuleParseError):
            parse_condition({"sun": "twilight"})

    def test_trigger_matches_enriched_clock_events(self):
        t = parse_trigger({"sun": "sunset", "offset_minutes": -30})
        assert t.matches(ClockTicked(hhmm="17:06", weekday=0, minutes_from_sunset=-30))
        assert not t.matches(ClockTicked(hhmm="17:07", weekday=0, minutes_from_sunset=-29))
        assert not t.matches(ClockTicked(hhmm="17:06", weekday=0))  # konum bilgisi yok

    def test_sun_condition_needs_context(self):
        ctx = lambda extras: RuleContext(None, lambda d, a: None, "disarmed", datetime.now(), extras)
        assert SunCondition("dark").is_satisfied_by(ctx({"is_dark": True}))
        assert SunCondition("light").is_satisfied_by(ctx({"is_dark": False}))
        assert not SunCondition("dark").is_satisfied_by(ctx({}))

    def test_scheduler_enriches_clock_events(self):
        now = {"t": datetime(2026, 12, 14, 17, 36)}
        bus, ticks = EventBus(), []
        bus.subscribe("clock.ticked", ticks.append)
        Scheduler(bus, clock=lambda: now["t"], sun=SunService(*IST, clock=lambda: now["t"])).tick()
        assert ticks[0].minutes_from_sunset == 0 and ticks[0].date == "2026-12-14"
        assert ticks[0].minutes_from_sunrise == 555


def test_sunset_routine_runs_on_the_right_minute_end_to_end():
    now = {"t": datetime(2026, 12, 14, 17, 34)}
    c = build_container(SettingsData(simulation=False, utc_offset_hours=3), clock=lambda: now["t"])
    c.devices.set_attribute("blinds-salon", "position", 80)
    for minute in range(4):  # 17:34 → 17:37
        now["t"] = datetime(2026, 12, 14, 17, 34 + minute)
        c.tick()
        if now["t"].minute < 36:
            assert c.devices.get("blinds-salon").get("position") == 80
    assert c.devices.get("blinds-salon").get("position") == 0
    assert c.devices.get("light-bahce").get("power") is True
    assert c.facade.dashboard()["sun"]["sunset"] == "17:36"


def test_night_entry_rule_uses_darkness_instead_of_fixed_hours():
    now = {"t": datetime(2026, 12, 14, 18, 0)}  # 22:00 değil ama hava karanlık
    c = build_container(SettingsData(simulation=False, utc_offset_hours=3), clock=lambda: now["t"])
    c.devices.report("motion-giris", "motion", True)
    assert c.devices.get("light-giris").get("power") is True
    now["t"] = datetime(2026, 12, 14, 12, 0)  # öğlen: aydınlık
    c.devices.set_attribute("light-giris", "power", False)
    c.devices.report("motion-giris", "motion", False)
    c.devices.report("motion-giris", "motion", True)
    assert c.devices.get("light-giris").get("power") is False
