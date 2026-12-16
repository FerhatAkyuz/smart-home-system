"""Özellik tabanlı testler (Hypothesis).

Elle seçilmiş örnekler yerine, bir *özelliğin* (değişmezin) binlerce
rastgele girdi için geçerli olduğu denetlenir. Hypothesis başarısız bir
girdi bulursa onu en küçük karşı örneğe indirger (shrinking).
"""

from datetime import date, datetime, timedelta
from itertools import pairwise

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from smarthome.application.automation import (
    AttributeCondition,
    RuleContext,
    SecurityModeCondition,
    TimeWindowCondition,
    parse_condition,
)
from smarthome.application.commands import CommandInvoker, SetAttributeCommand
from smarthome.application.devices import DeviceService
from smarthome.application.energy.meter import EnergyMeter
from smarthome.application.event_bus import EventBus
from smarthome.application.scheduler import Scheduler
from smarthome.domain.devices import AttributeSpec, Light, Thermostat
from smarthome.domain.exceptions import InvalidValueError
from smarthome.domain.solar import sun_times_utc
from smarthome.infrastructure.persistence.memory import (
    InMemoryDeviceRepository,
    InMemoryKeyValueStore,
    InMemoryRoomRepository,
)

FAST = settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])


# --------------------------------------------------------------- AttributeSpec
@FAST
@given(lo=st.integers(-1000, 1000), span=st.integers(0, 1000), value=st.integers(-5000, 5000))
def test_numeric_spec_accepts_exactly_its_range(lo, span, value):
    spec = AttributeSpec(int, minimum=lo, maximum=lo + span)
    if lo <= value <= lo + span:
        assert spec.coerce("x", value) == value
    else:
        try:
            spec.coerce("x", value)
            raise AssertionError("aralık dışı değer kabul edildi")
        except InvalidValueError:
            pass


@FAST
@given(st.booleans())
def test_booleans_are_never_numbers(flag):
    try:
        AttributeSpec(int, minimum=0, maximum=100).coerce("x", flag)
        raise AssertionError("bool sayı olarak kabul edildi")
    except InvalidValueError:
        pass


# --------------------------------------------------------------- Specification
times = st.builds(lambda h, m: f"{h:02d}:{m:02d}", st.integers(0, 23), st.integers(0, 59))
leaves = st.one_of(
    st.builds(
        lambda v, op: AttributeCondition("t", "temperature", op, v),
        st.integers(-10, 40),
        st.sampled_from(["==", "!=", ">", ">=", "<", "<="]),
    ),
    st.builds(lambda m: SecurityModeCondition(m), st.sampled_from(["disarmed", "armed_home", "armed_away"])),
    st.builds(TimeWindowCondition, times, times),
)
conditions = st.recursive(
    leaves,
    lambda inner: st.one_of(
        st.builds(lambda a, b: a & b, inner, inner),
        st.builds(lambda a, b: a | b, inner, inner),
        st.builds(lambda a: ~a, inner),
    ),
    max_leaves=8,
)
contexts = st.builds(
    lambda temp, mode, h, m: RuleContext(None, lambda d, a: temp, mode, datetime(2026, 12, 14, h, m)),
    st.integers(-10, 40),
    st.sampled_from(["disarmed", "armed_home", "armed_away"]),
    st.integers(0, 23),
    st.integers(0, 59),
)


@FAST
@given(conditions, conditions, contexts)
def test_de_morgan_and_double_negation(a, b, ctx):
    assert (~(a & b)).is_satisfied_by(ctx) == ((~a) | (~b)).is_satisfied_by(ctx)
    assert (~(a | b)).is_satisfied_by(ctx) == ((~a) & (~b)).is_satisfied_by(ctx)
    assert (~~a).is_satisfied_by(ctx) == a.is_satisfied_by(ctx)


@FAST
@given(conditions, contexts)
def test_json_round_trip_preserves_meaning(cond, ctx):
    """Interpreter: to_dict → parse → aynı ağaç, aynı sonuç."""
    parsed = parse_condition(cond.to_dict())
    assert parsed.to_dict() == cond.to_dict()
    assert parsed.is_satisfied_by(ctx) == cond.is_satisfied_by(ctx)


@FAST
@given(times, times, contexts)
def test_time_windows_partition_the_day(start, end, ctx):
    """[s, e) ve [e, s) pencereleri günü tam ikiye böler (s ≠ e)."""
    assume(start != end)
    a = TimeWindowCondition(start, end).is_satisfied_by(ctx)
    b = TimeWindowCondition(end, start).is_satisfied_by(ctx)
    assert a != b


# --------------------------------------------------------------- Cihaz + Command
light_ops = st.lists(
    st.one_of(
        st.tuples(st.just("power"), st.booleans()),
        st.tuples(st.just("brightness"), st.integers(0, 100)),
        st.tuples(st.just("color"), st.sampled_from(["#FFFFFF", "#FF8800", "#123456"])),
    ),
    min_size=1,
    max_size=12,
)


def _service():
    service = DeviceService(InMemoryDeviceRepository(), InMemoryRoomRepository(), EventBus())
    service.register(Light("L", device_id="l"))
    return service


@FAST
@given(light_ops)
def test_light_on_means_visible_light(ops):
    """Değişmez: açık bir lamba %0 parlaklıkta olamaz (açık ama karanlık lamba)."""
    light = Light("L")
    for attr, value in ops:
        light.set_attribute(attr, value)
        if light.get("power"):
            assert light.get("brightness") > 0, f"açık lamba %0: {ops}"


@FAST
@given(light_ops)
def test_undoing_everything_restores_initial_state(ops):
    """Değişmez: tüm komutlar geri alınınca cihaz başlangıç durumuna döner (yan etkiler dahil)."""
    service = _service()
    initial = service.get("l").state
    invoker = CommandInvoker()
    for attr, value in ops:
        invoker.execute(SetAttributeCommand(service, "l", attr, value), actor="u")
    while invoker.can_undo("u"):
        invoker.undo("u")
    assert service.get("l").state == initial


@FAST
@given(light_ops)
def test_undo_then_redo_is_identity(ops):
    service = _service()
    invoker = CommandInvoker()
    for attr, value in ops:
        invoker.execute(SetAttributeCommand(service, "l", attr, value), actor="u")
    final = service.get("l").state
    n = 0
    while invoker.can_undo("u"):
        invoker.undo("u")
        n += 1
    for _ in range(n):
        invoker.redo("u")
    assert service.get("l").state == final


# --------------------------------------------------------------- Enerji sayacı
@FAST
@given(st.lists(st.tuples(st.integers(0, 120), st.integers(0, 3000)), min_size=1, max_size=30))
def test_energy_counter_is_monotonic_and_bounded(steps):
    """Sayaç asla azalmaz ve en fazla (maks. güç × süre) kadar artar."""
    service = DeviceService(InMemoryDeviceRepository(), InMemoryRoomRepository(), EventBus())
    t = Thermostat("T", device_id="t")
    service.register(t)
    now = {"t": datetime(2026, 1, 1, 12, 0)}
    meter = EnergyMeter(service, InMemoryKeyValueStore(), clock=lambda: now["t"], max_gap_seconds=1e9)
    meter.update()
    previous, elapsed = 0.0, 0
    for seconds, _ in steps:
        now["t"] += timedelta(seconds=seconds)
        elapsed += seconds
        meter.update()
        assert meter.total_kwh() >= previous
        previous = meter.total_kwh()
    assert meter.total_kwh() <= 1500 * elapsed / 3600 / 1000 + 1e-9


# --------------------------------------------------------------- Zamanlayıcı
@FAST
@given(st.lists(st.integers(0, 600), min_size=1, max_size=25, unique=True))
def test_scheduler_runs_each_job_once_in_due_order(delays):
    now = {"t": datetime(2026, 1, 1)}
    s = Scheduler(EventBus(), clock=lambda: now["t"])
    ran: list[int] = []
    for d in delays:
        s.schedule(f"j{d}", d, lambda d=d: ran.append(d))
    for _ in range(0, 601, 37):
        now["t"] += timedelta(seconds=37)
        s.tick()
    assert ran == sorted(delays)


# --------------------------------------------------------------- Güneş
@FAST
@given(st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31)), st.floats(-60, 60), st.floats(-180, 180))
def test_sunrise_before_sunset_outside_polar_regions(day, lat, lon):
    t = sun_times_utc(day, lat, lon)
    assert t.polar is None
    length = t.sunset - t.sunrise
    assert timedelta(hours=5) < length < timedelta(hours=19)


# ------------------------------------------------------------- tatil modu
@settings(max_examples=300, deadline=None)
@given(
    day=st.dates(min_value=date(2020, 1, 1), max_value=date(2035, 12, 31)),
    start=st.integers(0, 24 * 60 - 2),
    length=st.integers(1, 12 * 60),
    n=st.integers(1, 6),
)
def test_vacation_plan_is_inside_window_and_never_overlaps(day, start, length, n):
    from smarthome.domain.vacation import plan_evening

    end = min(start + length, 24 * 60)
    assume(start < end)
    plan = plan_evening(day.isoformat(), [f"light-{i}" for i in range(n)], start, end)
    assert any(plan.values())  # ev asla tamamen karanlık kalmaz
    for intervals in plan.values():
        for i in intervals:
            assert start <= i.start < i.end <= end
        for a, b in pairwise(intervals):
            assert a.end <= b.start  # aynı ışık için çakışma yok
