import sqlite3
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.application.access import AuthorizationProxy
from smarthome.domain.exceptions import AuthenticationError, InvalidValueError
from smarthome.domain.users import Role, User
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container
from smarthome.infrastructure.persistence.sqlite import SQLiteDatabase, SQLiteUserRepository


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 14, 12, 0)

    def __call__(self):
        return self.now


@pytest.fixture
def ctx():
    clock = Clock()
    c = build_container(SettingsData(simulation=False, token_ttl_days=30), clock=clock)
    admin = AuthorizationProxy(c.facade, c.facade.authenticate("admin-token"))
    return c, clock, admin


def test_new_tokens_expire(ctx):
    c, clock, admin = ctx
    ayse = admin.create_user("Ayşe", "member")
    assert ayse["token_expires_at"] == "2027-01-13T12:00:00"
    assert c.facade.authenticate(ayse["token"]).name == "Ayşe"
    clock.now += timedelta(days=30)
    with pytest.raises(AuthenticationError, match="süresi dolmuş"):
        c.facade.authenticate(ayse["token"])
    c.facade.authenticate("admin-token")  # demo anahtarları süresiz


def test_rotate_own_token_invalidates_old_one(ctx):
    c, clock, admin = ctx
    ayse = admin.create_user("Ayşe", "member")
    clock.now += timedelta(days=29)
    me = AuthorizationProxy(c.facade, c.facade.authenticate(ayse["token"]))
    rotated = me.rotate_own_token(me.user.id)
    assert rotated["token"] != ayse["token"] and rotated["token_expires_at"].startswith("2027-02-11")
    with pytest.raises(AuthenticationError):
        c.facade.authenticate(ayse["token"])
    assert c.facade.authenticate(rotated["token"]).name == "Ayşe"


def test_admin_revoke_and_reset(ctx):
    c, _, admin = ctx
    ali = admin.create_user("Ali", "guest")
    revoked = admin.revoke_user(ali["id"])
    assert revoked["disabled"] is True
    with pytest.raises(AuthenticationError):
        c.facade.authenticate(ali["token"])  # eski anahtar artık hiçbir şeye karşılık gelmiyor
    reset = admin.reset_user_token(ali["id"])
    assert reset["disabled"] is False and c.facade.authenticate(reset["token"]).name == "Ali"
    with pytest.raises(InvalidValueError, match="Kendi hesabınızı"):
        admin.revoke_user("u-admin")
    with pytest.raises(InvalidValueError):
        admin.reset_user_token("yok")


def test_disabled_check_and_zero_ttl():
    u, _token = User.create("u", "x", Role.GUEST)
    u.revoke()
    with pytest.raises(AuthenticationError, match="devre dışı"):
        u.check_active(datetime.now())
    c = build_container(SettingsData(simulation=False, token_ttl_days=0))
    assert (
        AuthorizationProxy(c.facade, c.facade.authenticate("admin-token")).create_user("z", "guest")["token_expires_at"]
        is None
    )


def test_http_endpoints_and_permissions():
    with TestClient(create_app(build_container(SettingsData(simulation=False)))) as client:
        admin = {"Authorization": "Bearer admin-token"}
        u = client.post("/api/users", json={"name": "Can", "role": "member"}, headers=admin).json()
        mine = {"Authorization": f"Bearer {u['token']}"}
        assert client.post(f"/api/users/{u['id']}/revoke", headers=mine).status_code == 403  # üye yapamaz
        new = client.post("/api/me/token", headers=mine).json()
        assert client.get("/api/me", headers=mine).status_code == 401
        assert client.get("/api/me", headers={"Authorization": f"Bearer {new['token']}"}).json()["name"] == "Can"
        assert client.post(f"/api/users/{u['id']}/revoke", headers=admin).json()["disabled"] is True
        assert client.post(f"/api/users/{u['id']}/token", headers=admin).json()["token"]


def test_sqlite_persists_lifecycle_and_migrates(tmp_path):
    path = tmp_path / "v11.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, "
        "token_hash TEXT NOT NULL UNIQUE)"
    )
    conn.commit()
    conn.close()
    repo = SQLiteUserRepository(SQLiteDatabase(path))  # sütunlar eklenir
    u, token = User.create("u1", "Ferhat", Role.ADMIN, expires_at=datetime(2027, 1, 1))
    u.disabled = True
    repo.save(u)
    loaded = repo.by_token(token)
    assert loaded.token_expires_at == datetime(2027, 1, 1) and loaded.disabled is True
