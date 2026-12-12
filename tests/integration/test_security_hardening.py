"""Güvenlik sertleştirme testleri: hash'li anahtar, hız sınırı, başlıklar, göç."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.api.security import AuthRateLimiter
from smarthome.domain.exceptions import RateLimitedError
from smarthome.domain.users import hash_token
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container
from smarthome.infrastructure.persistence.sqlite import SQLiteDatabase, SQLiteUserRepository


@pytest.fixture
def client():
    with TestClient(create_app(build_container(SettingsData(simulation=False)))) as c:
        yield c


class TestRateLimiter:
    def test_blocks_after_max_failures_and_recovers(self):
        now = {"t": 0.0}
        rl = AuthRateLimiter(max_failures=3, window_seconds=60, clock=lambda: now["t"])
        for _ in range(3):
            rl.check("1.2.3.4")
            rl.failure("1.2.3.4")
        with pytest.raises(RateLimitedError) as exc:
            rl.check("1.2.3.4")
        assert exc.value.retry_after == 61
        rl.check("5.6.7.8")  # başka istemci etkilenmez
        now["t"] = 60.0
        rl.check("1.2.3.4")  # pencere doldu

    def test_success_resets(self):
        rl = AuthRateLimiter(max_failures=2)
        rl.failure("a")
        rl.success("a")
        rl.failure("a")
        rl.check("a")


class TestHttpHardening:
    def test_brute_force_gets_429_with_retry_after(self, client):
        for _ in range(10):
            assert client.get("/api/me", headers={"Authorization": "Bearer tahmin"}).status_code == 401
        blocked = client.get("/api/me", headers={"Authorization": "Bearer admin-token"})
        assert blocked.status_code == 429 and blocked.headers["Retry-After"]
        assert blocked.json()["error"]["code"] == "RATE_LIMITED"

    def test_security_headers(self, client):
        r = client.get("/")
        assert r.headers["X-Frame-Options"] == "DENY"
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert "script-src 'self'" in r.headers["Content-Security-Policy"]
        docs = client.get("/docs")
        assert "Content-Security-Policy" not in docs.headers  # Swagger CDN'den yüklenir
        assert docs.headers["X-Frame-Options"] == "DENY"

    def test_created_user_token_shown_once_and_never_listed(self, client):
        h = {"Authorization": "Bearer admin-token"}
        created = client.post("/api/users", json={"name": "Ayşe", "role": "guest"}, headers=h).json()
        assert len(created["token"]) >= 32
        listed = client.get("/api/users", headers=h).json()
        assert all("token" not in u and "token_hash" not in u for u in listed)
        assert client.get("/api/me", headers={"Authorization": f"Bearer {created['token']}"}).json()["name"] == "Ayşe"


def test_sqlite_v1_plaintext_tokens_are_migrated(tmp_path):
    path = tmp_path / "v1.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, "
                 "token TEXT NOT NULL UNIQUE)")
    conn.execute("INSERT INTO users VALUES ('u1', 'Ferhat', 'admin', 'eski-anahtar')")
    conn.commit()
    conn.close()
    db = SQLiteDatabase(path)
    raw = db.query("SELECT token_hash FROM users")[0]["token_hash"]
    assert raw == hash_token("eski-anahtar")  # artık düz metin yok
    assert SQLiteUserRepository(db).by_token("eski-anahtar").name == "Ferhat"
    SQLiteDatabase(path)  # ikinci açılış: göç tekrar çalışmaz
