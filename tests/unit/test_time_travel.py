"""Zamanda yolculuk: olayları ters oynatarak geçmiş durumu kurma."""

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from smarthome.application.event_log import EventLog
from smarthome.application.time_travel import TimeTravelService, to_utc
from smarthome.domain.devices import Light
from smarthome.domain.events import EnergyModeChanged, PresenceChanged, SecurityModeChanged
from smarthome.domain.exceptions import InvalidValueError
from smarthome.infrastructure.persistence.memory import InMemoryEventStore


def mark() -> datetime:
    """Şimdiki an; sonraki olayın kesinlikle daha geç zaman damgası almasını garanti eder."""
    moment = datetime.now(UTC)
    while datetime.now(UTC) <= moment:
        pass
    return moment


def _setup(env, capacity: int = 2000):
    store = InMemoryEventStore(capacity=capacity)
    EventLog(env.bus, store)
    modes = {"security": "disarmed", "energy": "comfort"}
    service = TimeTravelService(
        store,
        env.devices,
        security_mode=lambda: modes["security"],
        energy_mode=lambda: modes["energy"],
        presence=lambda: {"u1": True},
    )
    env.bus.publish(SecurityModeChanged(old_mode="disarmed", new_mode="disarmed"))  # depo T'den eski olsun
    return service, store, modes


def test_reverts_device_changes_after_t(env):
    service, _, _ = _setup(env)
    env.devices.set_attribute("light-salon", "brightness", 40)
    t = mark()
    env.devices.set_attribute("light-salon", "brightness", 90)
    env.devices.set_attribute("thermo", "target_temperature", 25)
    past = service.state_at(t)
    assert past["complete"] is True
    assert past["devices"]["light-salon"]["state"]["brightness"] == 40
    assert past["devices"]["thermo"]["state"]["target_temperature"] != 25
    changed = {(c["device_id"], c["attribute"]) for c in past["changes"]}
    assert ("light-salon", "brightness") in changed and ("thermo", "target_temperature") in changed


def test_modes_presence_and_connectivity(env):
    service, _, modes = _setup(env)
    t = mark()
    env.bus.publish(SecurityModeChanged(old_mode="disarmed", new_mode="armed_away"))
    env.bus.publish(EnergyModeChanged(old_mode="comfort", new_mode="eco"))
    env.bus.publish(PresenceChanged(user_id="u1", name="Ferhat", home=False))
    env.devices.set_online("plug-tv", False)
    modes.update(security="armed_away", energy="eco")
    past = service.state_at(t)
    assert past["security_mode"] == "disarmed" and past["energy_mode"] == "comfort"
    assert past["devices"]["plug-tv"]["online"] is True
    assert past["events_reverted"] >= 4


def test_devices_added_or_removed_later(env):
    service, _, _ = _setup(env)
    t = mark()
    env.devices.register(Light("Yeni Lamba", room_id="salon", device_id="light-new"))
    env.devices.remove("light-mutfak")
    past = service.state_at(t)
    assert "light-new" not in past["devices"]
    assert past["removed_since"] == ["light-mutfak"]


def test_incomplete_when_history_was_pruned(env):
    service, _, _ = _setup(env, capacity=3)
    t = mark()
    for v in (10, 20, 30, 40, 50):
        env.devices.set_attribute("light-salon", "brightness", v)
    past = service.state_at(t)
    assert past["complete"] is False and past["note"]


def test_future_is_rejected_and_naive_time_is_local(env):
    service, _, _ = _setup(env)
    with pytest.raises(InvalidValueError):
        service.state_at(datetime.now(UTC) + timedelta(hours=1))
    naive = datetime(2026, 12, 16, 12, 0)
    assert to_utc(naive) == naive.astimezone().astimezone(UTC)


ops = st.lists(
    st.tuples(
        st.sampled_from(["light-salon", "light-yatak", "thermo", "plug-tv"]),
        st.integers(0, 100),
    ),
    min_size=1,
    max_size=15,
)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(sequence=ops)
def test_property_every_past_snapshot_is_recovered(env, sequence):
    """Her işlemden önce alınan anlık görüntü, o ana yolculukla birebir geri kurulur."""
    service, _, _ = _setup(env)
    snapshots = []
    for device_id, raw in sequence:
        snapshots.append((mark(), {d.id: d.state for d in env.devices.list()}))
        if device_id == "thermo":
            env.devices.set_attribute("thermo", "target_temperature", 10 + raw % 20)
        elif device_id == "plug-tv":
            env.devices.set_attribute("plug-tv", "power", bool(raw % 2))
        else:
            env.devices.set_attribute(device_id, "brightness", raw)
    for moment, expected in snapshots:
        past = service.state_at(moment)
        assert {d: v["state"] for d, v in past["devices"].items()} == expected
