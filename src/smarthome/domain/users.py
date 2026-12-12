"""Kullanıcılar, roller ve yetkiler (RBAC)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from enum import Enum


class Permission(str, Enum):
    VIEW = "view"
    CONTROL_DEVICES = "control_devices"
    CONTROL_SECURITY_DEVICES = "control_security_devices"  # kilit, kamera
    MANAGE_DEVICES = "manage_devices"  # ekle/sil
    MANAGE_AUTOMATIONS = "manage_automations"
    MANAGE_SECURITY = "manage_security"
    MANAGE_USERS = "manage_users"


class Role(str, Enum):
    ADMIN = "admin"
    MEMBER = "member"
    GUEST = "guest"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(Permission),
    Role.MEMBER: frozenset(
        {
            Permission.VIEW,
            Permission.CONTROL_DEVICES,
            Permission.CONTROL_SECURITY_DEVICES,
            Permission.MANAGE_AUTOMATIONS,
            Permission.MANAGE_SECURITY,
        }
    ),
    Role.GUEST: frozenset({Permission.VIEW, Permission.CONTROL_DEVICES}),
}


def hash_token(token: str) -> str:
    """Erişim anahtarının SHA-256 özeti. Anahtarın kendisi hiçbir yerde saklanmaz."""
    return hashlib.sha256(f"smarthome-token::{token}".encode()).hexdigest()


@dataclass
class User:
    """Kullanıcı. Erişim anahtarı yalnızca *hash* olarak tutulur (parolalar gibi).

    Düz metin anahtar yalnızca oluşturulduğu anda bir kez döndürülür;
    veritabanı sızsa bile anahtarlar ele geçirilemez.
    """

    id: str
    name: str
    role: Role
    token_hash: str

    @classmethod
    def create(cls, user_id: str, name: str, role: Role, token: str | None = None) -> tuple[User, str]:
        plain = token or secrets.token_urlsafe(24)
        return cls(user_id, name, role, hash_token(plain)), plain

    def verify_token(self, token: str) -> bool:
        return hmac.compare_digest(self.token_hash, hash_token(token))

    def can(self, permission: Permission) -> bool:
        return permission in ROLE_PERMISSIONS[self.role]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role.value,
            "permissions": sorted(p.value for p in ROLE_PERMISSIONS[self.role]),
        }
