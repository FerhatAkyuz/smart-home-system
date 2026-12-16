"""API sözleşme fuzzing'inin bulduğu ihlallerin regresyon testleri (ADR-0024)."""

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}


@pytest.fixture
def client():
    with TestClient(create_app(build_container(SettingsData(simulation=False)))) as c:
        yield c


@pytest.mark.parametrize("value", ["1734300000", "0", "-5", "1.5e9", " 42 "])
@pytest.mark.parametrize("path", ["/api/events", "/api/events/stats", "/api/audit", "/api/audit/summary"])
def test_since_must_be_iso_8601(client, path, value):
    r = client.get(path, params={"since": value}, headers=ADMIN)
    assert r.status_code == 422, r.text


def test_iso_dates_still_work(client):
    assert client.get("/api/events", params={"since": "2026-12-16T10:00:00"}, headers=ADMIN).status_code == 200
    assert client.get("/api/events", params={"since": "2026-12-16T10:00:00+03:00"}, headers=ADMIN).status_code == 200
    assert client.get("/api/time-travel", params={"at": "1734300000"}, headers=ADMIN).status_code == 422


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/presence/me", {"home": 1}),
        ("/api/presence/me", {"home": "true"}),
        ("/api/vacation", {"enabled": 0}),
        ("/api/rules/night-entry-light/enabled", {"enabled": "yes"}),
        ("/api/energy/budget", {"monthly_budget": 100, "auto_eco": 1}),
    ],
)
def test_booleans_are_strict(client, path, body):
    method = {"/api/vacation": client.put, "/api/energy/budget": client.put}.get(path, client.post)
    if path.endswith("/enabled"):
        method = client.patch
    r = method(path, json=body, headers=ADMIN)
    assert r.status_code == 422, r.text


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("put", "/api/energy/budget", {"monthly_budget": "100"}),  # fuzz'ın nadiren ürettiği vaka
        ("post", "/api/devices/light-salon/fade", {"to": "50", "duration_seconds": 10}),
        ("post", "/api/devices/light-salon/fade", {"to": 50, "duration_seconds": "10"}),
    ],
)
def test_numeric_strings_are_rejected(client, method, path, body):
    assert getattr(client, method)(path, json=body, headers=ADMIN).status_code == 422


def test_integers_are_still_valid_floats(client):
    assert client.put("/api/energy/budget", json={"monthly_budget": 100}, headers=ADMIN).status_code == 200
