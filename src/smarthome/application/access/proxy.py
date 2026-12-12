"""Yetkilendirme — Protection Proxy deseni.

``AuthorizationProxy``, ``SmartHomeFacade`` ile **aynı arayüzü** sunar; her
çağrıdan önce kullanıcının rolünün gerekli izne sahip olup olmadığını
denetler ve işlemi gerçekleştiren kullanıcıyı (actor) otomatik ekler.

İzinler facade metotları üzerinde ``@requires(Permission.X)`` ile
bildirimsel (declarative) olarak tanımlanır. Böylece yetki mantığı iş
mantığından ayrılır (Separation of Concerns) ve sunum katmanı yetkiyi
unutamaz: API yalnızca proxy'yi görür.
"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any, TypeVar

from smarthome.domain.devices.base import DeviceType
from smarthome.domain.exceptions import PermissionDeniedError
from smarthome.domain.users import Permission, User

F = TypeVar("F", bound=Callable[..., Any])

SECURITY_DEVICE_TYPES = {DeviceType.DOOR_LOCK, DeviceType.CAMERA}


def requires(permission: Permission) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        func.__required_permission__ = permission  # type: ignore[attr-defined]
        return func

    return decorator


class AuthorizationProxy:
    def __init__(self, target: Any, user: User) -> None:
        self._target = target
        self.user = user

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._target, name)
        if not callable(attr) or name.startswith("_"):
            return attr
        permission: Permission = getattr(attr, "__required_permission__", Permission.VIEW)
        self._check(permission, name)
        accepts_actor = "actor" in inspect.signature(attr).parameters

        @functools.wraps(attr)
        def guarded(*args: Any, **kwargs: Any) -> Any:
            if name == "control_device":
                self._check_device_control(args[0] if args else kwargs["device_id"])
            if accepts_actor and "actor" not in kwargs:
                kwargs["actor"] = self.user.name
            return attr(*args, **kwargs)

        return guarded

    def _check(self, permission: Permission, operation: str) -> None:
        if not self.user.can(permission):
            raise PermissionDeniedError(
                f"'{self.user.name}' ({self.user.role.value}) kullanıcısının '{operation}' işlemi için "
                f"'{permission.value}' yetkisi yok"
            )

    def _check_device_control(self, device_id: str) -> None:
        device = self._target.get_device(device_id)
        if device.type in SECURITY_DEVICE_TYPES:
            self._check(Permission.CONTROL_SECURITY_DEVICES, f"{device.type.value} kontrolü")
