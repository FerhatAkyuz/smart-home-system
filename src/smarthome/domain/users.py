"""Kullanıcılar, roller ve yetkiler (RBAC)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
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


@dataclass
class User:
    id: str
    name: str
    role: Role
    token: str = field(default_factory=lambda: secrets.token_hex(16))

    def can(self, permission: Permission) -> bool:
        return permission in ROLE_PERMISSIONS[self.role]

    def to_dict(self, include_token: bool = False) -> dict:
        data = {"id": self.id, "name": self.name, "role": self.role.value,
                "permissions": sorted(p.value for p in ROLE_PERMISSIONS[self.role])}
        if include_token:
            data["token"] = self.token
        return data
