"""FastAPI uygulama fabrikası."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from smarthome import __version__
from smarthome.api.dependencies import authenticate, get_home
from smarthome.api.errors import install_error_handlers
from smarthome.api.idempotency import IdempotencyStore, make_idempotency_middleware
from smarthome.api.observability import (
    MetricsRegistry,
    collect_gauges,
    make_request_middleware,
    subscribe_domain_metrics,
)
from smarthome.api.routers import automation, devices, system
from smarthome.api.security import (
    CONTENT_SECURITY_POLICY,
    CSP_EXEMPT_PREFIXES,
    SECURITY_HEADERS,
    AuthRateLimiter,
)
from smarthome.api.websocket import WebSocketBroadcaster
from smarthome.domain.exceptions import AuthenticationError, RateLimitedError
from smarthome.infrastructure.config import Settings
from smarthome.infrastructure.container import Container, build_container

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"

DESCRIPTION = """
**Akıllı Ev Otomasyon Sistemi** — Yazılım Tasarımı ve Mimarisi dönem projesi.

Kimlik doğrulama: `Authorization: Bearer <token>` başlığı.
Demo anahtarları: `admin-token` (Yönetici), `member-token` (Aile), `guest-token` (Misafir).

Sağ üstteki **Authorize** düğmesine `admin-token` yazarak tüm uç noktaları deneyebilirsiniz.
"""


def create_app(container: Container | None = None, start_simulation: bool | None = None) -> FastAPI:
    container = container or build_container(Settings().data)
    broadcaster = WebSocketBroadcaster(container.bus)
    simulate = container.settings.simulation if start_simulation is None else start_simulation

    async def heartbeat() -> None:
        while True:
            try:
                container.tick()
            except Exception:
                logger.exception("Kalp atışı hatası")
            await asyncio.sleep(1)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        broadcaster.bind_loop(asyncio.get_running_loop())
        beat = asyncio.get_running_loop().create_task(heartbeat())
        if simulate:
            container.simulator.start(container.settings.tick_seconds)
        yield
        beat.cancel()
        await container.simulator.stop()

    app = FastAPI(title="Akıllı Ev API", version=__version__, description=DESCRIPTION, lifespan=lifespan)
    app.state.container = container
    app.state.broadcaster = broadcaster
    app.state.auth_limiter = AuthRateLimiter()
    metrics = MetricsRegistry()
    app.state.metrics = metrics
    subscribe_domain_metrics(metrics, container)
    install_error_handlers(app)

    # Middleware sırası (içten dışa): idempotency → güvenlik başlıkları → metrik/istek kimliği.
    # Tekrar oynatılan yanıtlar da güvenlik başlıklarını ve X-Request-ID'yi alır.
    idempotency = IdempotencyStore()
    app.state.idempotency = idempotency
    app.middleware("http")(make_idempotency_middleware(idempotency))

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if not request.url.path.startswith(CSP_EXEMPT_PREFIXES):
            response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response

    # En dıştaki katman: süreyi ölçer, X-Request-ID ekler, erişim günlüğü yazar
    app.middleware("http")(make_request_middleware(metrics))

    @app.get(
        "/api/metrics",
        tags=["Sistem"],
        response_class=PlainTextResponse,
        summary="Prometheus metrikleri (kimlik gerektirir)",
    )
    async def prometheus_metrics(_home=Depends(get_home)) -> PlainTextResponse:
        body = metrics.render(collect_gauges(container, lambda: broadcaster.client_count))
        return PlainTextResponse(body, media_type="text/plain; version=0.0.4; charset=utf-8")

    for module in (devices, automation, system):
        app.include_router(module.router)

    @app.websocket("/ws")
    async def events_socket(ws: WebSocket) -> None:
        try:
            user = authenticate(ws, container, ws.query_params.get("token"))  # type: ignore[arg-type]
        except (AuthenticationError, RateLimitedError):
            await ws.close(code=4401)
            return
        await ws.accept()
        queue = broadcaster.connect()
        await ws.send_json({"topic": "hello", "user": user.name, "role": user.role.value})
        try:
            while True:
                message = await queue.get()
                await ws.send_text(message)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            broadcaster.disconnect(queue)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(STATIC_DIR / "index.html")

    return app
