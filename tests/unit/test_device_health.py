from datetime import datetime, timedelta

from smarthome.application.health import DeviceHealthMonitor
from smarthome.domain.events import DeviceHealthWarning
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 14, 10, 0)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def warnings_of(env):
    return [e for e in env.events if isinstance(e, DeviceHealthWarning)]


class TestWatchdog:
    def test_silent_sensor_goes_offline_and_recovers_on_report(self, env):
        clock = Clock()
        mon = DeviceHealthMonitor(env.devices, env.bus, clock=clock, sensor_timeout_seconds=60)
        clock.advance(30)
        env.devices.report("temp-salon", "temperature", 21.0)  # bu sensör konuşuyor
        clock.advance(40)  # diğer sensörler 70 sn sessiz
        mon.tick()
        assert env.devices.get("temp-salon").online
        assert not env.devices.get("motion-salon").online
        assert env.devices.get("light-salon").online  # eyleyiciler izlenmez
        silent = [w for w in warnings_of(env) if w.kind == "silent"]
        assert {w.device_id for w in silent} == {"motion-salon", "contact-front", "smoke-kitchen"}
        mon.tick()  # aynı cihaz için tekrar uyarı yok (artık çevrimdışı)
        assert len([w for w in warnings_of(env) if w.kind == "silent"]) == 3
        env.devices.report("motion-salon", "motion", True)  # geri döndü
        assert env.devices.get("motion-salon").online

    def test_heartbeat_keeps_sensor_alive(self, env):
        clock = Clock()
        mon = DeviceHealthMonitor(env.devices, env.bus, clock=clock, sensor_timeout_seconds=60)
        for _ in range(4):
            clock.advance(50)
            env.devices.heartbeat("smoke-kitchen")
            mon.tick()
        assert env.devices.get("smoke-kitchen").online
        env.devices.set_online("contact-front", False)
        env.devices.heartbeat("contact-front")  # çevrimdışı cihazdan nabız → çevrimiçi
        assert env.devices.get("contact-front").online

    def test_battery_warnings_with_hysteresis(self, env):
        mon = DeviceHealthMonitor(env.devices, env.bus, clock=Clock())
        lock = env.devices.get("lock-front")
        lock.update_battery(18)
        mon.tick()
        mon.tick()
        assert [w.kind for w in warnings_of(env)] == ["battery_low"]
        lock.update_battery(4)
        mon.tick()
        assert warnings_of(env)[-1].kind == "battery_critical" and warnings_of(env)[-1].severity == "critical"
        lock.update_battery(100)  # pil değişti
        mon.tick()
        lock.update_battery(15)
        mon.tick()
        assert [w.kind for w in warnings_of(env)] == ["battery_low", "battery_critical", "battery_low"]

    def test_report_and_summary(self, env):
        clock = Clock()
        mon = DeviceHealthMonitor(env.devices, env.bus, clock=clock, sensor_timeout_seconds=100)
        env.devices.get("lock-front").update_battery(10)
        env.devices.set_online("light-mutfak", False)
        clock.advance(60)  # sensörler eşiğin yarısını aştı → uyarı
        rows = {r["id"]: r for r in mon.report()}
        assert rows["light-mutfak"]["status"] == "offline"
        assert rows["lock-front"]["status"] == "warning" and rows["lock-front"]["battery"] == 10
        assert rows["temp-salon"]["status"] == "warning" and rows["temp-salon"]["seconds_since_seen"] == 60
        assert rows["light-salon"]["status"] == "ok"
        assert mon.report()[0]["status"] == "offline"  # en kötüler önce
        env.devices.remove("light-mutfak")
        assert sum(mon.summary().values()) == 9


def test_health_warning_becomes_notification_and_dashboard_field():
    clock = Clock()
    c = build_container(SettingsData(simulation=False, sensor_timeout_seconds=30), clock=clock)
    clock.advance(31)
    c.tick()
    notes = c.facade.notifications()["items"]
    assert any(n["title"] == "🩺 Cihaz sağlığı" and n["severity"] == "warning" for n in notes)
    assert c.facade.dashboard()["health"]["offline"] >= 1
    assert c.facade.device_health()["devices"][0]["status"] == "offline"


def test_simulator_heartbeats_prevent_false_alarms():
    clock = Clock()
    c = build_container(SettingsData(sensor_timeout_seconds=60), clock=clock, simulator_seed=3)
    c.simulator.contact_probability = 0  # kontak sensörleri hiç durum değiştirmiyor
    for _ in range(60):  # 120 sn simülasyon (2 sn adım)
        clock.advance(2)
        c.simulator.tick()
        c.tick()
    assert all(d.online for d in c.devices.list())
