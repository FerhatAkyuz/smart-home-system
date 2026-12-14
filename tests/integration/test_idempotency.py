import pytest
from fastapi.testclient import TestClient

from smarthome.api.app import create_app
from smarthome.api.idempotency import IdempotencyStore
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container

ADMIN = {"Authorization": "Bearer admin-token"}


@pytest.fixture
def client():
    with TestClient(create_app(build_container(SettingsData(simulation=False)))) as c:
        yield c


def history_len(client):
    return len(client.get("/api/history?limit=200", headers=ADMIN).json()["items"])


def test_retried_scene_activation_runs_once(client):
    before = history_len(client)
    h = {**ADMIN, "Idempotency-Key": "film-gecesi-0001"}
    first = client.post("/api/scenes/movie-night/activate", headers=h)
    again = client.post("/api/scenes/movie-night/activate", headers=h)  # ağ koptu, istemci tekrar gönderdi
    assert first.status_code == again.status_code == 200
    assert again.json() == first.json()
    assert again.headers["Idempotent-Replayed"] == "true" and "Idempotent-Replayed" not in first.headers
    assert again.headers["X-Frame-Options"] == "DENY" and again.headers["X-Request-ID"]
    assert history_len(client) == before + 1  # yalnızca bir kez çalıştı


def test_toggle_is_not_flipped_twice(client):
    h = {**ADMIN, "Idempotency-Key": "toggle-abcdefgh"}
    body = {"attribute": "power", "value": True}
    client.post("/api/devices/light-banyo/control", json=body, headers=h)
    client.post("/api/history/undo", headers=ADMIN)  # kullanıcı geri aldı
    replay = client.post("/api/devices/light-banyo/control", json=body, headers=h)
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert client.get("/api/devices/light-banyo", headers=ADMIN).json()["state"]["power"] is False


def test_key_reuse_with_different_body_and_scoping(client):
    h = {**ADMIN, "Idempotency-Key": "abc-12345678"}
    client.post("/api/devices/light-banyo/control", json={"attribute": "power", "value": True}, headers=h)
    reused = client.post("/api/devices/light-banyo/control", json={"attribute": "power", "value": False}, headers=h)
    assert reused.status_code == 422 and reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    other_user = client.post(
        "/api/devices/light-banyo/control",
        json={"attribute": "power", "value": False},
        headers={"Authorization": "Bearer member-token", "Idempotency-Key": "abc-12345678"},
    )
    assert other_user.status_code == 200 and "Idempotent-Replayed" not in other_user.headers
    other_path = client.post("/api/devices/light-mutfak/control", json={"attribute": "power", "value": True}, headers=h)
    assert other_path.status_code == 200  # anahtar yol başına


def test_errors_are_replayed_but_bad_keys_and_get_are_ignored(client):
    h = {**ADMIN, "Idempotency-Key": "bad-value-0001"}
    body = {"attribute": "brightness", "value": 500}
    assert client.post("/api/devices/light-banyo/control", json=body, headers=h).status_code == 422
    replay = client.post("/api/devices/light-banyo/control", json=body, headers=h)
    assert replay.status_code == 422 and replay.headers["Idempotent-Replayed"] == "true"
    short = client.post("/api/devices/light-banyo/control", json=body, headers={**ADMIN, "Idempotency-Key": "x"})
    assert short.json()["error"]["code"] == "INVALID_IDEMPOTENCY_KEY"
    get = client.get("/api/devices/light-banyo", headers={**ADMIN, "Idempotency-Key": "get-ignored-1"})
    assert "Idempotent-Replayed" not in get.headers


class TestStore:
    def test_ttl_in_progress_and_5xx(self):
        now = {"t": 0.0}
        store = IdempotencyStore(ttl_seconds=60, max_entries=2, clock=lambda: now["t"])
        assert store.begin("k1", "f") is None
        assert store.begin("k1", "f").status is None  # hâlâ işleniyor
        store.complete("k1", 200, b"ok", {})
        assert store.begin("k1", "f").body == b"ok"
        store.begin("k2", "f")
        store.complete("k2", 503, b"", {})  # 5xx saklanmaz
        assert store.begin("k2", "f") is None
        store.begin("k3", "f")
        assert store.begin("k1", "f") is None  # kapasite → en eski atıldı
        now["t"] = 61
        assert store.begin("k3", "f") is None  # süre doldu
        store.abandon("k3")
        store.complete("yok", 200, b"", {})  # bilinmeyen anahtar sessizce yok sayılır


def test_in_progress_duplicate_gets_409():
    import hashlib

    from fastapi import FastAPI

    from smarthome.api.idempotency import make_idempotency_middleware

    store = IdempotencyStore()
    app = FastAPI()
    app.middleware("http")(make_idempotency_middleware(store))
    calls = []

    @app.post("/api/slow")
    async def slow():
        calls.append(1)
        return {"ok": True}

    scope = hashlib.sha256(b"").hexdigest()[:16]
    # İlk istek hâlâ işleniyormuş gibi kaydı "başlamış" durumda bırak
    store.begin(f"{scope}:POST:/api/slow:dup-key-123", hashlib.sha256(b"").hexdigest())
    with TestClient(app) as c:
        r = c.post("/api/slow", headers={"Idempotency-Key": "dup-key-123"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "REQUEST_IN_PROGRESS"
    assert calls == []
