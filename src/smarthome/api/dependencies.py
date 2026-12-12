"""FastAPI bağımlılıkları: konteyner erişimi ve kimlik doğrulama.

İstemci erişim anahtarını şu yollardan biriyle gönderebilir:
``Authorization: Bearer <token>``, ``X-API-Token: <token>`` veya
``?token=<token>`` (WebSocket için).
"""

from __future__ import annotations

from fastapi import Depends, Request

from smarthome.application.access import AuthorizationProxy
from smarthome.infrastructure.container import Container


def get_container(request: Request) -> Container:
    return request.app.state.container


def extract_token(request: Request) -> str | None:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("x-api-token") or request.query_params.get("token")


def get_home(request: Request, container: Container = Depends(get_container)) -> AuthorizationProxy:
    """Kimliği doğrulanmış kullanıcı adına çalışan facade proxy'si."""
    user = container.facade.authenticate(extract_token(request))
    return AuthorizationProxy(container.facade, user)
