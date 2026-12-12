"""FastAPI uygulama fabrikası."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from smarthome import __version__
from smarthome.api.errors import install_error_handlers
from smarthome.api.routers import automation, devices, system
from smarthome.api.websocket import WebSocketBroadcaster
from smarthome.domain.exceptions import AuthenticationError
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
            except Exception:  # noqa: BLE001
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
    install_error_handlers(app)
    for module in (devices, automation, system):
        app.include_router(module.router)

    @app.websocket("/ws")
    async def events_socket(ws: WebSocket) -> None:
        token = ws.query_params.get("token")
        try:
            user = container.facade.authenticate(token)
        except AuthenticationError:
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
