"""Denetim kaydı uç noktaları ve SQLite kalıcılığı."""

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}
MEMBER = {"Authorization": "Bearer member-token"}
GUEST = {"Authorization": "Bearer guest-token"}


def _client(db: str = "") -> TestClient:
    return TestClient(create_app(build_container(SettingsData(simulation=False, db_path=db))))


@pytest.fixture
def client():
    with _client() as c:
        yield c


def test_actions_are_logged_with_actor_and_outcome(client):
    client.post("/api/devices/light-salon/control", json={"attribute": "power", "value": True}, headers=MEMBER)
    client.delete("/api/rules/night-entry-light", headers=GUEST)  # 403
    client.post("/api/security/disarm", json={"pin": "9999"}, headers=MEMBER)  # hatalı PIN
    rows = client.get("/api/audit", headers=ADMIN).json()
    assert [(r["actor"], r["action"], r["outcome"]) for r in rows[:3]] == [
        ("Aile Üyesi", "disarm_security", "error"),
        ("Misafir", "delete_rule", "denied"),
        ("Aile Üyesi", "control_device", "ok"),
    ]
    assert rows[0]["params"]["pin"] == "***"
    denied = client.get("/api/audit", params={"outcome": "denied"}, headers=ADMIN).json()
    assert len(denied) == 1 and denied[0]["target"] == "night-entry-light"


def test_audit_is_admin_only_and_hidden_from_event_stream(client):
    client.post("/api/devices/light-salon/control", json={"attribute": "power", "value": True}, headers=MEMBER)
    assert client.get("/api/audit", headers=MEMBER).status_code == 403
    topics = {e["topic"] for e in client.get("/api/events?limit=500", headers=GUEST).json()}
    assert not any(t.startswith("audit.") for t in topics)
    # yetkisiz okuma denemesinin kendisi de kayda geçer
    assert client.get("/api/audit", params={"action": "audit_log"}, headers=ADMIN).json()[0]["outcome"] == "denied"


def test_summary_and_csv(client):
    client.post("/api/scenes/movie-night/activate", headers=ADMIN)
    summary = client.get("/api/audit/summary", headers=ADMIN).json()
    assert summary["by_outcome"]["ok"] >= 1 and "Ferhat" in summary["by_actor"]
    r = client.get("/api/audit.csv", headers=ADMIN)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0] == "occurred_at,actor,role,action,target,outcome,error_code,params"


def test_audit_survives_restart(tmp_path):
    db = str(tmp_path / "audit.db")
    with _client(db) as c:
        c.post("/api/devices/light-salon/control", json={"attribute": "power", "value": True}, headers=ADMIN)
    with _client(db) as c:
        rows = c.get("/api/audit", params={"action": "control_device"}, headers=ADMIN).json()
        assert rows and rows[0]["actor"] == "Ferhat"
