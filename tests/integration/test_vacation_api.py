"""Tatil modu uç noktaları."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}
GUEST = {"Authorization": "Bearer guest-token"}


@pytest.fixture
def client():
    # Saat dilimi sabit: test, çalıştığı makinenin yerel saatinden (CI = UTC) bağımsız olmalı
    container = build_container(
        SettingsData(simulation=False, utc_offset_hours=3), clock=lambda: datetime(2026, 12, 16, 14, 0)
    )
    with TestClient(create_app(container)) as c:
        c.container = container
        yield c


def test_status_includes_tonights_plan(client):
    body = client.get("/api/vacation", headers=GUEST).json()
    assert body["enabled"] is False
    assert body["plan"]["window"]["start"].startswith("17:")  # İstanbul, 16 Aralık gün batımı ≈ 17:36
    assert set(body["plan"]["lights"]) == set(body["lights"]) and len(body["lights"]) >= 5


def test_enable_requires_security_permission(client):
    assert client.put("/api/vacation", json={"enabled": True}, headers=GUEST).status_code == 403
    r = client.put("/api/vacation", json={"enabled": True, "end": "23:00"}, headers=ADMIN)
    assert r.status_code == 200 and r.json()["enabled"] is True and r.json()["end"] == "23:00"
    assert client.get("/api/dashboard", headers=ADMIN).json()["vacation"] is True


def test_invalid_input(client):
    assert client.put("/api/vacation", json={"enabled": True, "end": "9pm"}, headers=ADMIN).status_code == 422
    r = client.put("/api/vacation", json={"enabled": True, "lights": ["lock-front"]}, headers=ADMIN)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_VALUE"
