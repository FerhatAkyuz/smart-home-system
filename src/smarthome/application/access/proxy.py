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
from typing import Any, Protocol, TypeVar

from smarthome.domain.devices.base import DeviceType
from smarthome.domain.exceptions import PermissionDeniedError, SmartHomeError
from smarthome.domain.users import Permission, User

F = TypeVar("F", bound=Callable[..., Any])

SECURITY_DEVICE_TYPES = {DeviceType.DOOR_LOCK, DeviceType.CAMERA}


def _bind(signature: inspect.Signature, args: tuple, kwargs: dict) -> dict[str, Any]:
    try:
        bound = signature.bind_partial(*args, **kwargs)
    except TypeError:
        return {}
    return {k: v for k, v in bound.arguments.items() if k != "actor"}


def requires(permission: Permission) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        func.__required_permission__ = permission  # type: ignore[attr-defined]
        return func

    return decorator


#: VIEW yetkisiyle çalışan ama durumu değiştiren işlemler de denetlenir
AUDITED_VIEW_OPERATIONS = frozenset({"set_my_presence", "rotate_own_token"})


class AuditSink(Protocol):
    def record(
        self,
        actor: str,
        role: str,
        action: str,
        params: dict[str, Any] | None = None,
        outcome: str = "ok",
        error_code: str | None = None,
    ) -> dict: ...


class AuthorizationProxy:
    def __init__(self, target: Any, user: User, audit: AuditSink | None = None) -> None:
        self._target = target
        self.user = user
        self._audit = audit

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._target, name)
        if not callable(attr) or name.startswith("_"):
            return attr
        permission: Permission = getattr(attr, "__required_permission__", Permission.VIEW)
        audited = self._audit is not None and (permission != Permission.VIEW or name in AUDITED_VIEW_OPERATIONS)
        signature = inspect.signature(attr)
        if audited and not self.user.can(permission):
            # Reddi çağrı anına ertele: hedef ve parametreler de kayda geçsin
            @functools.wraps(attr)
            def denied(*args: Any, **kwargs: Any) -> Any:
                self._record(name, _bind(signature, args, kwargs), "denied", PermissionDeniedError.code)
                self._check(permission, name)

            return denied
        self._check(permission, name)
        accepts_actor = "actor" in signature.parameters

        @functools.wraps(attr)
        def guarded(*args: Any, **kwargs: Any) -> Any:
            params = _bind(signature, args, kwargs) if audited else {}
            try:
                if name == "control_device":
                    self._check_device_control(args[0] if args else kwargs["device_id"])
                if accepts_actor and "actor" not in kwargs:
                    kwargs["actor"] = self.user.name
                result = attr(*args, **kwargs)
            except SmartHomeError as exc:
                if audited:
                    outcome = "denied" if isinstance(exc, PermissionDeniedError) else "error"
                    self._record(name, params, outcome, exc.code)
                raise
            if audited:
                self._record(name, params, "ok")
            return result

        return guarded

    def _record(self, action: str, params: dict[str, Any], outcome: str, error_code: str | None = None) -> None:
        if self._audit is not None:
            self._audit.record(self.user.name, self.user.role.value, action, params, outcome, error_code)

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
