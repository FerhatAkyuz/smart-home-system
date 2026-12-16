"""E2E ortak fikstürleri: gerçek uvicorn sunucusu (rastgele boş port)."""

import socket
import threading
import time

import pytest

pytest.importorskip("playwright.sync_api")

import uvicorn

from smarthome.api.app import create_app
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.container import build_container


@pytest.fixture(scope="module")
def server():
    container = build_container(SettingsData(simulation=False))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(create_app(container), host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}", container
    srv.should_exit = True
    thread.join(timeout=5)
