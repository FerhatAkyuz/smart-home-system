"""Performans ölçümleri — NFR-08 ("komut yanıtı < 50 ms") doğrulaması.

Çalıştırma:  python benchmarks/run.py [--rules 500] [--sqlite]

Ölçülenler:
  1. Facade üzerinden cihaz komutu (komut + olay + kural değerlendirme + kalıcılık)
  2. HTTP üzerinden cihaz komutu (FastAPI + kimlik + proxy + middleware'ler)
  3. Sensör olayı başına kural motoru maliyeti, kural sayısına göre ölçeklenme
  4. EventBus ham yayın kapasitesi
"""

from __future__ import annotations

import argparse
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.application.event_bus import EventBus
from smarthome.domain.events import SecurityModeChanged
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container


def percentiles(samples_ms: list[float]) -> dict[str, float]:
    s = sorted(samples_ms)
    pick = lambda q: s[min(len(s) - 1, int(q * len(s)))]  # noqa: E731
    return {
        "p50": round(statistics.median(s), 3),
        "p95": round(pick(0.95), 3),
        "p99": round(pick(0.99), 3),
        "max": round(s[-1], 3),
    }


def timed(fn, n: int) -> dict[str, float]:
    samples = []
    for i in range(n):
        t0 = time.perf_counter()
        fn(i)
        samples.append((time.perf_counter() - t0) * 1000)
    return percentiles(samples)


def add_rules(container, count: int) -> None:
    for i in range(count):
        container.rules.create(
            {
                "name": f"Yük kuralı {i}",
                "trigger": {
                    "event": "sensor.reported",
                    "device_id": "temp-salon",
                    "attribute": "temperature",
                    "above": 100,
                },  # hiç eşleşmez: saf değerlendirme maliyeti
                "condition": {"all": [{"sun": "dark"}, {"device": "light-salon", "attribute": "power", "value": True}]},
                "actions": [{"type": "set", "device_id": "light-banyo", "attribute": "power", "value": True}],
            }
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=500)
    parser.add_argument("--sqlite", action="store_true")
    args = parser.parse_args()

    tmp = tempfile.mkdtemp()
    settings = SettingsData(simulation=False, db_path=f"{tmp}/bench.db" if args.sqlite else "")
    backend = "SQLite" if args.sqlite else "bellek"
    print(f"\n== Kalıcılık: {backend}, {args.n} ölçüm ==\n")

    c = build_container(settings)
    r = timed(lambda i: c.facade.control_device("light-salon", "brightness", 10 + i % 90, actor="b"), args.n)
    print(f"1. Facade cihaz komutu (ms)          {r}")

    with TestClient(create_app(build_container(settings))) as client:
        h = {"Authorization": "Bearer admin-token"}
        r = timed(
            lambda i: client.post(
                "/api/devices/light-salon/control", json={"attribute": "brightness", "value": 10 + i % 90}, headers=h
            ),
            args.n,
        )
        print(f"2. HTTP cihaz komutu (ms)            {r}")
        r = timed(lambda i: client.get("/api/devices", headers=h), args.n)
        print(f"   HTTP cihaz listesi (ms)           {r}")

    print("\n3. Sensör olayı başına maliyet (kural sayısına göre):")
    for count in (8, 100, 500):
        c = build_container(SettingsData(simulation=False, db_path=f"{tmp}/rules{count}.db" if args.sqlite else ""))
        add_rules(c, count - len(c.rules.list()))
        r = timed(lambda i, c=c: c.devices.report("temp-salon", "temperature", 20 + (i % 10) / 10), min(args.n, 300))
        print(f"   {count:>4} kural (ms)                  {r}")

    bus = EventBus()
    for _ in range(5):
        bus.subscribe("*", lambda e: None)
    event = SecurityModeChanged(old_mode="a", new_mode="b")
    t0 = time.perf_counter()
    for _ in range(100_000):
        bus.publish(event)
    rate = 100_000 / (time.perf_counter() - t0)
    print(f"\n4. EventBus (5 abone)                 {rate:,.0f} olay/sn")


if __name__ == "__main__":
    main()
