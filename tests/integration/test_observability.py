import re

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.api.observability import MetricsRegistry
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}


@pytest.fixture
def client():
    with TestClient(create_app(build_container(SettingsData(simulation=False)))) as c:
        yield c


def test_request_id_generated_or_propagated(client):
    r = client.get("/api/health")
    assert re.fullmatch(r"[0-9a-f]{16}", r.headers["X-Request-ID"])
    assert r.headers["Server-Timing"].startswith("app;dur=")
    assert client.get("/api/health", headers={"X-Request-ID": "istek-42"}).headers["X-Request-ID"] == "istek-42"
    evil = client.get("/api/health", headers={"X-Request-ID": 'a" b<script>'}).headers["X-Request-ID"]
    assert evil != 'a" b<script>'  # geçersiz kimlik yenisiyle değiştirilir


def test_metrics_requires_auth_and_exposes_prometheus_text(client):
    assert client.get("/api/metrics").status_code == 401
    client.post("/api/devices/light-banyo/control", json={"attribute": "power", "value": True}, headers=ADMIN)
    client.get("/api/devices/nope", headers=ADMIN)
    body = client.get("/api/metrics", headers=ADMIN)
    assert body.headers["content-type"].startswith("text/plain")
    text = body.text
    assert (
        'smarthome_http_requests_total{method="POST",route="/api/devices/{device_id}/control",status="200"} 1' in text
    )
    assert 'route="/api/devices/{device_id}",status="404"' in text  # rota şablonu: kardinalite sabit
    assert 'smarthome_events_total{topic="device.state_changed"}' in text
    assert re.search(r"^smarthome_devices 24$", text, re.M)
    assert 'smarthome_security_mode{mode="disarmed"} 1' in text
    assert "smarthome_http_request_duration_seconds_bucket" in text and 'le="+Inf"' in text
    assert "/api/metrics" not in text.split("smarthome_http_requests_total", 1)[1].split("# HELP", 1)[0]


def test_registry_histogram_is_cumulative():
    r = MetricsRegistry()
    for s in (0.001, 0.02, 0.02, 3.0):
        r.observe_latency(s, route="/x")
    r.inc("c_total", "yardım", route='a"b')
    text = r.render([])
    assert 'smarthome_http_request_duration_seconds_bucket{route="/x",le="0.005"} 1' in text
    assert 'smarthome_http_request_duration_seconds_bucket{route="/x",le="0.025"} 3' in text
    assert 'smarthome_http_request_duration_seconds_bucket{route="/x",le="+Inf"} 4' in text
    assert 'c_total{route="a\\"b"} 1' in text  # etiket kaçışı
    assert r.counter_value("c_total", route='a"b') == 1
