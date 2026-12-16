"""FastAPI bağımlılıkları: konteyner erişimi ve kimlik doğrulama.

İstemci erişim anahtarını şu yollardan biriyle gönderebilir:
``Authorization: Bearer <token>``, ``X-API-Token: <token>`` veya
``?token=<token>`` (WebSocket için).
"""

from __future__ import annotations

from fastapi import Depends, Request

from smarthome.api.security import AuthRateLimiter
from smarthome.application.access import AuthorizationProxy
from smarthome.domain.exceptions import AuthenticationError
from smarthome.domain.users import User
from smarthome.infrastructure.container import Container


def get_container(request: Request) -> Container:
    return request.app.state.container


def extract_token(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("x-api-token") or request.query_params.get("token")


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def authenticate(request: Request, container: Container, token: str | None) -> User:
    """Hız sınırlı kimlik doğrulama (HTTP ve WebSocket ortak)."""
    limiter: AuthRateLimiter = request.app.state.auth_limiter
    key = client_key(request)
    limiter.check(key)
    try:
        user = container.facade.authenticate(token)
    except AuthenticationError:
        limiter.failure(key)
        raise
    limiter.success(key)
    return user


def get_home(request: Request, container: Container = Depends(get_container)) -> AuthorizationProxy:
    """Kimliği doğrulanmış kullanıcı adına çalışan facade proxy'si."""
    user = authenticate(request, container, extract_token(request))
    return AuthorizationProxy(container.facade, user, audit=container.audit)
