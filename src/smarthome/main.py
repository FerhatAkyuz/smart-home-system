"""Uygulamayı başlatır: ``python -m smarthome.main`` veya ``smarthome`` komutu."""

from __future__ import annotations

import argparse
import logging
import os

import uvicorn

from smarthome.api.app import create_app
from smarthome.infrastructure.config import Settings
from smarthome.infrastructure.container import build_container


def run() -> None:
    parser = argparse.ArgumentParser(description="Akıllı Ev Otomasyon Sistemi")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--db", help="SQLite dosyası (verilmezse bellek içi)")
    parser.add_argument("--no-sim", action="store_true", help="Sensör simülatörünü kapat")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    settings = Settings()
    if args.db:
        settings.override(db_path=args.db)
    if args.no_sim:
        settings.override(simulation=False)

    exposed = args.host not in ("127.0.0.1", "localhost", "::1")
    default_secrets = settings.admin_token == "admin-token" or settings.security_pin == "1234"  # noqa: S105
    if exposed and default_secrets:
        print(
            "⚠️  UYARI: Sunucu ağa açık ama varsayılan demo anahtarı/PIN kullanılıyor!\n"
            "    SMARTHOME_ADMIN_TOKEN ve SMARTHOME_PIN ortam değişkenlerini değiştirin."
        )

    app = create_app(build_container(settings.data))
    print(f"\n🏠  Akıllı Ev paneli:  http://{args.host}:{args.port}")
    print(f"📘  API dokümantasyonu: http://{args.host}:{args.port}/docs")
    print("🔑  Demo anahtarları: admin-token | member-token | guest-token\n")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    run()
