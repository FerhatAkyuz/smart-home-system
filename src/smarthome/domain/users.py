"""Kullanıcılar, roller ve yetkiler (RBAC)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from smarthome.domain.exceptions import AuthenticationError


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
    #: v1.2 — anahtarın son geçerlilik zamanı (None: süresiz, ör. demo hesapları)
    token_expires_at: datetime | None = None
    #: v1.2 — iptal edilmiş hesap; yönetici yeni anahtar verene kadar giriş yapamaz
    disabled: bool = False

    @classmethod
    def create(
        cls, user_id: str, name: str, role: Role, token: str | None = None, expires_at: datetime | None = None
    ) -> tuple[User, str]:
        plain = token or secrets.token_urlsafe(24)
        return cls(user_id, name, role, hash_token(plain), expires_at), plain

    def verify_token(self, token: str) -> bool:
        return hmac.compare_digest(self.token_hash, hash_token(token))

    def issue_token(self, expires_at: datetime | None) -> str:
        """Yeni anahtar üretir; eskisi anında geçersiz olur. Düz metin yalnızca burada döner."""
        plain = secrets.token_urlsafe(24)
        self.token_hash = hash_token(plain)
        self.token_expires_at = expires_at
        self.disabled = False
        return plain

    def revoke(self) -> None:
        """Hesabı devre dışı bırakır ve mevcut anahtarı tahmin edilemez bir değerle ezer."""
        self.token_hash = hash_token(secrets.token_urlsafe(32))
        self.disabled = True

    def check_active(self, now: datetime) -> None:
        if self.disabled:
            raise AuthenticationError("Hesap devre dışı bırakılmış; yöneticiden yeni anahtar isteyin")
        if self.token_expires_at is not None and now >= self.token_expires_at:
            raise AuthenticationError("Erişim anahtarının süresi dolmuş; yenileyin veya yöneticiye başvurun")

    def can(self, permission: Permission) -> bool:
        return permission in ROLE_PERMISSIONS[self.role]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role.value,
            "permissions": sorted(p.value for p in ROLE_PERMISSIONS[self.role]),
            "token_expires_at": self.token_expires_at.isoformat(timespec="seconds") if self.token_expires_at else None,
            "disabled": self.disabled,
        }
