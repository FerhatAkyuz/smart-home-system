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
from datetime import datetime
from pathlib import Path

from smarthome.application.ports import (
    DeviceRepository,
    EventStore,
    KeyValueStore,
    RoomRepository,
    UserRepository,
)
from smarthome.domain.devices.base import Device
from smarthome.domain.exceptions import UnknownDeviceTypeError
from smarthome.domain.home import Room
from smarthome.domain.users import Role, User, hash_token
from smarthome.infrastructure.factory import DeviceFactory
from smarthome.infrastructure.persistence.memory import _iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, floor TEXT NOT NULL, icon TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY, type TEXT NOT NULL, vendor TEXT NOT NULL, name TEXT NOT NULL,
    room_id TEXT REFERENCES rooms(id) ON DELETE SET NULL, online INTEGER NOT NULL, state TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
    token_expires_at TEXT, disabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, device_id TEXT,
    occurred_at TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_topic ON events(topic);
CREATE INDEX IF NOT EXISTS ix_events_device ON events(device_id);
CREATE INDEX IF NOT EXISTS ix_events_time ON events(occurred_at);
CREATE TABLE IF NOT EXISTS audit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, device_id TEXT,
    occurred_at TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_time ON audit_log(occurred_at);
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
        self._add_column_if_missing("devices", "version", "INTEGER NOT NULL DEFAULT 0")  # v1.1 → v1.2
        self._add_column_if_missing("users", "token_expires_at", "TEXT")
        self._add_column_if_missing("users", "disabled", "INTEGER NOT NULL DEFAULT 0")
        self.lock = threading.RLock()

    def _add_column_if_missing(self, table: str, column: str, ddl: str) -> None:
        cols = [r[1] for r in self.conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if column not in cols:
            with self.conn:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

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
        #: Türü artık bilinmeyen cihazlar (ör. eklentisi kaldırılmış). Satır silinmez:
        #: eklenti yeniden kurulunca cihaz durumuyla birlikte geri gelir.
        self.dormant: list[dict] = []
        for row in db.query("SELECT * FROM devices"):
            record = {**dict(row), "state": json.loads(row["state"])}
            try:
                device = factory.from_record(record)
            except UnknownDeviceTypeError:
                self.dormant.append({"id": record["id"], "type": record["type"], "name": record["name"]})
                continue
            self._identity_map[device.id] = device

    def get(self, entity_id: str) -> Device | None:
        return self._identity_map.get(entity_id)

    def list(self) -> list[Device]:
        return list(self._identity_map.values())

    def save(self, entity: Device) -> None:
        r = self._factory.to_record(entity)
        self._db.execute(
            "INSERT INTO devices(id,type,vendor,name,room_id,online,state,version) VALUES(?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET type=excluded.type, vendor=excluded.vendor, name=excluded.name, "
            "room_id=excluded.room_id, online=excluded.online, state=excluded.state, version=excluded.version",
            (
                r["id"],
                r["type"],
                r["vendor"],
                r["name"],
                r["room_id"],
                int(r["online"]),
                json.dumps(r["state"]),
                r["version"],
            ),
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
        expires = row["token_expires_at"]
        return User(
            id=row["id"],
            name=row["name"],
            role=Role(row["role"]),
            token_hash=row["token_hash"],
            token_expires_at=datetime.fromisoformat(expires) if expires else None,
            disabled=bool(row["disabled"]),
        )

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
            "INSERT INTO users(id,name,role,token_hash,token_expires_at,disabled) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, role=excluded.role, token_hash=excluded.token_hash, "
            "token_expires_at=excluded.token_expires_at, disabled=excluded.disabled",
            (
                entity.id,
                entity.name,
                entity.role.value,
                entity.token_hash,
                entity.token_expires_at.isoformat() if entity.token_expires_at else None,
                int(entity.disabled),
            ),
        )

    def delete(self, entity_id: str) -> bool:
        return self._db.execute("DELETE FROM users WHERE id=?", (entity_id,)).rowcount > 0


class SQLiteKeyValueStore(KeyValueStore):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def put(self, namespace: str, key: str, value: dict) -> None:
        self._db.execute(
            "INSERT INTO kv(namespace,key,value) VALUES(?,?,?) ON CONFLICT(namespace,key) DO UPDATE SET "
            "value=excluded.value",
            (namespace, key, json.dumps(value, ensure_ascii=False)),
        )

    def get(self, namespace: str, key: str) -> dict | None:
        rows = self._db.query("SELECT value FROM kv WHERE namespace=? AND key=?", (namespace, key))
        return json.loads(rows[0]["value"]) if rows else None

    def all(self, namespace: str) -> dict[str, dict]:
        return {
            r["key"]: json.loads(r["value"])
            for r in self._db.query("SELECT key, value FROM kv WHERE namespace=? ORDER BY rowid", (namespace,))
        }

    def remove(self, namespace: str, key: str) -> bool:
        return self._db.execute("DELETE FROM kv WHERE namespace=? AND key=?", (namespace, key)).rowcount > 0


class SQLiteEventStore(EventStore):
    """Kalıcı olay deposu. ``retention`` satırı aşınca en eski olaylar budanır."""

    #: Tablo adı parametre olarak bağlanamaz; yalnızca bu sabit listeden seçilir (SQL enjeksiyonu yok)
    TABLES = ("events", "audit_log")

    def __init__(
        self, db: SQLiteDatabase, retention: int = 50_000, prune_every: int = 500, table: str = "events"
    ) -> None:
        if table not in self.TABLES:
            raise ValueError(f"Bilinmeyen olay tablosu: {table}")
        self._table = table
        self._db = db
        self.retention = retention
        self.prune_every = prune_every
        self._since_prune = 0

    def append(self, event: dict) -> None:
        self._db.execute(
            f"INSERT INTO {self._table}(topic, device_id, occurred_at, payload) VALUES(?,?,?,?)",
            (
                event["topic"],
                event.get("device_id"),
                event["occurred_at"],
                json.dumps(event, ensure_ascii=False, default=str),
            ),
        )
        self._since_prune += 1
        if self._since_prune >= self.prune_every:
            self._since_prune = 0
            self.prune()

    def prune(self) -> int:
        return self._db.execute(
            f"DELETE FROM {self._table} WHERE seq <= (SELECT MAX(seq) FROM {self._table}) - ?",  # noqa: S608
            (self.retention,),
        ).rowcount

    @staticmethod
    def _where(topic_prefix, device_id, since) -> tuple[str, list]:
        clauses, params = [], []
        if topic_prefix:  # LIKE yerine substr: joker karakter kaçışı gerekmez
            clauses.append("substr(topic, 1, ?) = ?")
            params += [len(topic_prefix), topic_prefix]
        if device_id:
            clauses.append("device_id = ?")
            params.append(device_id)
        if since is not None:
            clauses.append("occurred_at >= ?")
            params.append(_iso(since))
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params

    def query(self, limit=50, topic_prefix=None, device_id=None, since=None) -> list[dict]:
        where, params = self._where(topic_prefix, device_id, since)
        # where yalnızca sabit parçalardan kurulur; değerler parametre (?) olarak geçer
        rows = self._db.query(
            f"SELECT payload FROM {self._table}{where} ORDER BY seq DESC LIMIT ?",  # noqa: S608
            (*params, limit),
        )
        return [json.loads(r["payload"]) for r in rows]

    def count(self) -> int:
        return self._db.query(f"SELECT COUNT(*) AS n FROM {self._table}")[0]["n"]  # noqa: S608

    def oldest_at(self) -> str | None:
        rows = self._db.query(f"SELECT occurred_at FROM {self._table} ORDER BY seq ASC LIMIT 1")  # noqa: S608
        return rows[0]["occurred_at"] if rows else None

    def count_by_topic(self, since=None) -> dict[str, int]:
        where, params = self._where(None, None, since)
        rows = self._db.query(
            f"SELECT topic, COUNT(*) AS n FROM {self._table}{where} GROUP BY topic",  # noqa: S608
            tuple(params),
        )
        return {r["topic"]: r["n"] for r in rows}
