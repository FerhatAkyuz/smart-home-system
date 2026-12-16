"""Enerji bütçesi uç noktaları ve bildirim entegrasyonu."""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}
MEMBER = {"Authorization": "Bearer member-token"}
GUEST = {"Authorization": "Bearer guest-token"}


@pytest.fixture
def client():
    container = build_container(SettingsData(simulation=False), clock=lambda: datetime(2026, 12, 16, 12, 0))
    with TestClient(create_app(container)) as c:
        c.container = container
        yield c


def test_budget_lifecycle(client):
    assert client.get("/api/energy/budget", headers=GUEST).json()["current"] is None
    assert client.put("/api/energy/budget", json={"monthly_budget": 500}, headers=GUEST).status_code == 403
    r = client.put("/api/energy/budget", json={"monthly_budget": 500, "auto_eco": True}, headers=MEMBER)
    assert r.status_code == 200 and r.json()["current"]["level"] == "ok"
    assert client.get("/api/dashboard", headers=GUEST).json()["budget"]["budget"] == 500
    assert client.put("/api/energy/budget", json={"monthly_budget": None}, headers=ADMIN).json()["current"] is None


def test_overspend_notifies_and_switches_to_eco(client):
    c = client.container
    client.put("/api/energy/budget", json={"monthly_budget": 100, "auto_eco": True}, headers=ADMIN)
    c.energy.meter.daily_kwh["2026-12-01"] = 80.0  # ₺208 > ₺100
    c.budget.check()
    notes = client.get("/api/notifications", headers=ADMIN).json()["items"]
    assert any("bütçe" in n["title"].lower() and n["severity"] == "critical" for n in notes)
    assert c.energy.current_mode == "eco"
    assert client.get("/api/energy/budget", headers=ADMIN).json()["current"]["level"] == "exceeded"


def test_validation(client):
    assert client.put("/api/energy/budget", json={"monthly_budget": -1}, headers=ADMIN).status_code == 422
    r = client.put("/api/energy/budget", json={"monthly_budget": 100, "warn_at_percent": 5}, headers=ADMIN)
    assert r.status_code == 422
