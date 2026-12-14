"""Performans gereksinimlerinin (NFR-08) sürekli doğrulanması.

Eşikler, CI makinelerinin yavaşlığına karşı ölçülen değerlerin ~20-40 katı
pay bırakılarak seçildi; amaç mikro ölçüm değil, **gerilemeyi** (ör. kural
önbelleğinin bozulması → 60 kat yavaşlama) yakalamaktır.
Ayrıntılı ölçüm: ``python benchmarks/run.py``.
"""

import statistics
import time

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.application.automation import RuleParseError
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container


def p95(fn, n=200):
    samples = []
    for i in range(n):
        t0 = time.perf_counter()
        fn(i)
        samples.append((time.perf_counter() - t0) * 1000)
    samples.sort()
    return samples[int(0.95 * len(samples))], statistics.median(samples)


def test_nfr08_http_command_under_50ms():
    with TestClient(create_app(build_container(SettingsData(simulation=False)))) as client:
        h = {"Authorization": "Bearer admin-token"}
        worst, _ = p95(
            lambda i: client.post(
                "/api/devices/light-salon/control", json={"attribute": "brightness", "value": 10 + i % 90}, headers=h
            )
        )
    assert worst < 50, f"HTTP komut p95 = {worst:.1f} ms (NFR-08: < 50 ms)"


def test_facade_command_with_sqlite_under_25ms(tmp_path):
    c = build_container(SettingsData(simulation=False, db_path=str(tmp_path / "p.db")))
    worst, _ = p95(lambda i: c.facade.control_device("light-salon", "brightness", 10 + i % 90, actor="p"))
    assert worst < 25, f"SQLite facade komutu p95 = {worst:.1f} ms"


def test_rule_engine_scales_with_relevant_rules_not_all_rules():
    """500 kural varken bir sensör olayının maliyeti 8 kurallı evden belirgin artmamalı."""
    c = build_container(SettingsData(simulation=False))
    for i in range(500):
        c.rules.create(
            {
                "name": f"r{i}",
                "trigger": {"event": "device.state_changed", "device_id": "light-banyo"},
                "actions": [{"type": "notify", "message": "x"}],
            }
        )
    worst, median = p95(lambda i: c.devices.report("temp-salon", "temperature", 20 + (i % 10) / 10))
    assert worst < 5, f"500 kuralla sensör olayı p95 = {worst:.2f} ms (önbellek/indeks bozulmuş olabilir)"
    assert median < 1


class TestRuleCacheCorrectness:
    @pytest.fixture
    def c(self):
        return build_container(SettingsData(simulation=False))

    def test_index_follows_enable_disable_update_delete(self, c):
        rules = c.rules
        r = rules.create(
            {
                "name": "x",
                "trigger": {"event": "device.state_changed", "device_id": "light-banyo"},
                "actions": [{"type": "notify", "message": "m"}],
            }
        )
        assert r.id in {x.id for x in rules.candidates("device.state_changed")}
        rules.set_enabled(r.id, False)
        assert r.id not in {x.id for x in rules.candidates("device.state_changed")}
        rules.set_enabled(r.id, True)
        rules.update(r.id, {"trigger": {"time": "07:00"}})
        assert r.id in {x.id for x in rules.candidates("clock.ticked")}
        assert r.id not in {x.id for x in rules.candidates("device.state_changed")}
        rules.delete(r.id)
        assert r.id not in {x.id for x in rules.list()}

    def test_failed_validation_does_not_corrupt_cache(self, c):
        a = c.rules.create(
            {
                "name": "A",
                "enabled": False,
                "trigger": {"event": "device.state_changed", "device_id": "light-cocuk"},
                "actions": [{"type": "set", "device_id": "light-banyo", "attribute": "power", "value": True}],
            }
        )
        c.rules.create(
            {
                "name": "B",
                "trigger": {"event": "device.state_changed", "device_id": "light-banyo"},
                "actions": [{"type": "set", "device_id": "light-cocuk", "attribute": "power", "value": True}],
            }
        )
        with pytest.raises(RuleParseError, match="döngü"):
            c.rules.set_enabled(a.id, True)
        cached = next(r for r in c.rules.list() if r.id == a.id)
        assert cached.enabled is False  # get() kopya döndürdüğü için önbellek değişmedi

    def test_fire_count_persists_through_cache(self, tmp_path):
        settings = SettingsData(simulation=False, db_path=str(tmp_path / "r.db"))
        c1 = build_container(settings)
        c1.facade.run_rule("weekday-morning")
        c1.database.close()
        assert build_container(settings).rules.get("weekday-morning").fire_count == 1
