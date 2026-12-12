from datetime import datetime, timedelta, timezone

import pytest

from smarthome.domain.events import DeviceStateChanged, SecurityModeChanged
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container
from smarthome.infrastructure.persistence.memory import InMemoryEventStore
from smarthome.infrastructure.persistence.sqlite import SQLiteDatabase, SQLiteEventStore


def ev(device, attr="power", t=None, topic_cls=DeviceStateChanged):
    e = topic_cls(device_id=device, device_type="light", room_id=None, attribute=attr, old_value=False,
                  new_value=True)
    d = e.to_dict()
    d["occurred_at"] = (t or datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)).isoformat()
    return d


@pytest.fixture(params=["memory", "sqlite"])
def store(request):
    return InMemoryEventStore() if request.param == "memory" else SQLiteEventStore(SQLiteDatabase())


class TestEventStoreContract:
    """Aynı sözleşme testleri iki adaptöre de uygulanır (Liskov)."""

    def test_query_filters_and_order(self, store):
        base = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
        for i, dev in enumerate(["a", "b", "a", "c"]):
            store.append(ev(dev, t=base + timedelta(minutes=i)))
        store.append(SecurityModeChanged(old_mode="x", new_mode="y").to_dict())
        assert store.count() == 5
        assert [e["device_id"] for e in store.query(topic_prefix="device.")] == ["c", "a", "b", "a"]
        assert len(store.query(device_id="a")) == 2
        assert len(store.query(limit=2)) == 2
        assert [e["device_id"] for e in store.query(topic_prefix="device", since=base + timedelta(minutes=2))] == ["c", "a"]
        assert store.query(topic_prefix="security.")[0]["new_mode"] == "y"
        assert store.count_by_topic() == {"device.state_changed": 4, "security.mode_changed": 1}

    def test_prefix_is_literal(self, store):
        store.append(ev("a"))
        assert store.query(topic_prefix="device_") == []  # '_' joker değildir
        assert store.query(topic_prefix="%") == []


def test_sqlite_retention_prunes_oldest():
    s = SQLiteEventStore(SQLiteDatabase(), retention=10, prune_every=5)
    for i in range(23):
        s.append(ev(f"d{i}"))
    assert s.count() <= 15
    assert s.query(limit=1)[0]["device_id"] == "d22"


def test_events_survive_restart(tmp_path):
    settings = SettingsData(db_path=str(tmp_path / "home.db"), simulation=False)
    c1 = build_container(settings)
    c1.facade.control_device("light-banyo", "power", True, actor="t")
    c1.database.close()
    c2 = build_container(settings)
    hist = c2.facade.recent_events(device_id="light-banyo")
    assert hist and hist[0]["new_value"] is True
    assert c2.facade.event_stats()["by_topic"]["device.state_changed"] >= 1
