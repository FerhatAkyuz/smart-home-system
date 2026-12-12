"""SQLite kalıcılık adaptörleri.

* **Repository** — Uygulama katmanı SQL bilmez; yalnızca port arayüzlerini
  kullanır. Bellek içi ve SQLite uygulamaları birbirinin yerine geçebilir
  (Liskov).
* **Identity Map** — Aynı kimlikli cihaz için bellekte tek nesne tutulur;
  ``get`` her çağrıda veritabanından yeni nesne üretmez. Yazmalar
  *write-through* olarak hem haritaya hem veritabanına yapılır.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from smarthome.application.ports import DeviceRepository, KeyValueStore, RoomRepository, UserRepository
from smarthome.domain.devices.base import Device
from smarthome.domain.home import Room
from smarthome.domain.users import Role, User, hash_token
from smarthome.infrastructure.factory import DeviceFactory

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, floor TEXT NOT NULL, icon TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY, type TEXT NOT NULL, vendor TEXT NOT NULL, name TEXT NOT NULL,
    room_id TEXT REFERENCES rooms(id) ON DELETE SET NULL, online INTEGER NOT NULL, state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS kv (
    namespace TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (namespace, key)
);
"""


class SQLiteDatabase:
    """Tek bağlantı + kilit; SQLite için yeterli ve basit bir Unit of Work sınırı."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._migrate_plaintext_tokens()
        self.conn.executescript(SCHEMA)
        self.lock = threading.RLock()

    def _migrate_plaintext_tokens(self) -> None:
        """v1.0 veritabanlarında düz metin 'token' sütununu hash'e dönüştürür."""
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(users)").fetchall()]
        if "token" not in cols:
            return
        with self.conn:
            for user_id, token in self.conn.execute("SELECT id, token FROM users").fetchall():
                self.conn.execute("UPDATE users SET token=? WHERE id=?", (hash_token(token), user_id))
            self.conn.execute("ALTER TABLE users RENAME COLUMN token TO token_hash")

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self.lock, self.conn:
            return self.conn.execute(sql, params)

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    def is_empty(self) -> bool:
        return not self.query("SELECT 1 FROM rooms LIMIT 1") and not self.query("SELECT 1 FROM devices LIMIT 1")

    def close(self) -> None:
        self.conn.close()


class SQLiteDeviceRepository(DeviceRepository):
    def __init__(self, db: SQLiteDatabase, factory: DeviceFactory) -> None:
        self._db = db
        self._factory = factory
        self._identity_map: dict[str, Device] = {}
        for row in db.query("SELECT * FROM devices"):
            device = factory.from_record({**dict(row), "state": json.loads(row["state"])})
            self._identity_map[device.id] = device

    def get(self, entity_id: str) -> Device | None:
        return self._identity_map.get(entity_id)

    def list(self) -> list[Device]:
        return list(self._identity_map.values())

    def save(self, entity: Device) -> None:
        r = self._factory.to_record(entity)
        self._db.execute(
            "INSERT INTO devices(id,type,vendor,name,room_id,online,state) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET type=excluded.type, vendor=excluded.vendor, name=excluded.name, "
            "room_id=excluded.room_id, online=excluded.online, state=excluded.state",
            (r["id"], r["type"], r["vendor"], r["name"], r["room_id"], int(r["online"]), json.dumps(r["state"])),
        )
        self._identity_map[entity.id] = entity

    def delete(self, entity_id: str) -> bool:
        self._identity_map.pop(entity_id, None)
        return self._db.execute("DELETE FROM devices WHERE id=?", (entity_id,)).rowcount > 0


class SQLiteRoomRepository(RoomRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def get(self, entity_id: str) -> Room | None:
        rows = self._db.query("SELECT * FROM rooms WHERE id=?", (entity_id,))
        return Room(**dict(rows[0])) if rows else None

    def list(self) -> list[Room]:
        return [Room(**dict(r)) for r in self._db.query("SELECT * FROM rooms ORDER BY floor, rowid")]

    def save(self, entity: Room) -> None:
        self._db.execute(
            "INSERT INTO rooms(id,name,floor,icon) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "name=excluded.name, floor=excluded.floor, icon=excluded.icon",
            (entity.id, entity.name, entity.floor, entity.icon),
        )

    def delete(self, entity_id: str) -> bool:
        return self._db.execute("DELETE FROM rooms WHERE id=?", (entity_id,)).rowcount > 0


class SQLiteUserRepository(UserRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    @staticmethod
    def _to_user(row: sqlite3.Row) -> User:
        return User(id=row["id"], name=row["name"], role=Role(row["role"]), token_hash=row["token_hash"])

    def get(self, entity_id: str) -> User | None:
        rows = self._db.query("SELECT * FROM users WHERE id=?", (entity_id,))
        return self._to_user(rows[0]) if rows else None

    def list(self) -> list[User]:
        return [self._to_user(r) for r in self._db.query("SELECT * FROM users ORDER BY rowid")]

    def by_token(self, token: str) -> User | None:
        rows = self._db.query("SELECT * FROM users WHERE token_hash=?", (hash_token(token),))
        return self._to_user(rows[0]) if rows else None

    def save(self, entity: User) -> None:
        self._db.execute(
            "INSERT INTO users(id,name,role,token_hash) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "name=excluded.name, role=excluded.role, token_hash=excluded.token_hash",
            (entity.id, entity.name, entity.role.value, entity.token_hash),
        )

    def delete(self, entity_id: str) -> bool:
        return self._db.execute("DELETE FROM users WHERE id=?", (entity_id,)).rowcount > 0


class SQLiteKeyValueStore(KeyValueStore):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def put(self, namespace: str, key: str, value: dict) -> None:
        self._db.execute(
            "INSERT INTO kv(namespace,key,value) VALUES(?,?,?) ON CONFLICT(namespace,key) DO UPDATE SET "
            "value=excluded.value", (namespace, key, json.dumps(value, ensure_ascii=False)))

    def get(self, namespace: str, key: str) -> dict | None:
        rows = self._db.query("SELECT value FROM kv WHERE namespace=? AND key=?", (namespace, key))
        return json.loads(rows[0]["value"]) if rows else None

    def all(self, namespace: str) -> dict[str, dict]:
        return {r["key"]: json.loads(r["value"])
                for r in self._db.query("SELECT key, value FROM kv WHERE namespace=? ORDER BY rowid", (namespace,))}

    def remove(self, namespace: str, key: str) -> bool:
        return self._db.execute("DELETE FROM kv WHERE namespace=? AND key=?", (namespace, key)).rowcount > 0
