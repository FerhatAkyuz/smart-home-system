"""Uygulama ayarları — Singleton deseni.

Ayarlar ortam değişkenlerinden bir kez okunur ve süreç boyunca tek bir
örnek paylaşılır. Testlerde ``Settings.reset()`` ile sıfırlanabilir ya da
``Settings.override(...)`` ile değerler değiştirilebilir.

| Ortam değişkeni            | Varsayılan        | Açıklama                              |
|----------------------------|-------------------|---------------------------------------|
| SMARTHOME_HOME_NAME        | Akıllı Evim       | Ev adı                                |
| SMARTHOME_DB               | (boş = bellek)    | SQLite dosya yolu                     |
| SMARTHOME_SIMULATION       | 1                 | Sensör simülatörü açık/kapalı         |
| SMARTHOME_TICK_SECONDS     | 2.0               | Simülasyon adım aralığı               |
| SMARTHOME_TARIFF           | 2.6               | Elektrik birim fiyatı (₺/kWh)         |
| SMARTHOME_PIN              | 1234              | Alarm PIN'i                           |
| SMARTHOME_ADMIN_TOKEN      | admin-token       | Demo yönetici anahtarı                |
| SMARTHOME_SEED             | 1                 | Örnek ev verisi yüklensin mi          |
| SMARTHOME_EXIT_DELAY       | 30                | Alarm çıkış gecikmesi (sn)            |
| SMARTHOME_ENTRY_DELAY      | 20                | Alarm giriş gecikmesi (sn)            |
| SMARTHOME_SENSOR_TIMEOUT   | 180               | Sessiz sensör çevrimdışı eşiği (sn)   |
| SMARTHOME_TOKEN_TTL_DAYS   | 90                | Yeni erişim anahtarlarının ömrü (gün) |
| SMARTHOME_LATITUDE         | 41.0082           | Enlem (gün doğumu/batımı için)        |
| SMARTHOME_LONGITUDE        | 28.9784           | Boylam                                |
| SMARTHOME_UTC_OFFSET       | (sistem)          | Saat dilimi farkı (ör. 3)             |
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, fields, replace
from typing import Any, ClassVar


class SingletonMeta(type):
    _instances: ClassVar[dict[type, Any]] = {}
    _lock: ClassVar[threading.Lock] = threading.Lock()

    def __call__(cls, *args: Any, **kwargs: Any) -> Any:
        if cls not in SingletonMeta._instances:
            with SingletonMeta._lock:  # çift kontrollü kilitleme (thread-safe)
                if cls not in SingletonMeta._instances:
                    SingletonMeta._instances[cls] = super().__call__(*args, **kwargs)
        return SingletonMeta._instances[cls]


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on", "evet"}


@dataclass(frozen=True)
class SettingsData:
    home_name: str = "Akıllı Evim"
    db_path: str = ""
    simulation: bool = True
    tick_seconds: float = 2.0
    tariff_per_kwh: float = 2.6
    security_pin: str = "1234"
    admin_token: str = "admin-token"
    seed: bool = True
    exit_delay_seconds: int = 30
    entry_delay_seconds: int = 20
    sensor_timeout_seconds: int = 180
    token_ttl_days: int = 90
    auto_arm: bool = True  # son kişi çıkınca alarmı kur, ilk gelende kapat
    plugins: str = ""  # "modül:register,..." — kurulu entry point'lere ek olarak
    latitude: float = 41.0082  # İstanbul
    longitude: float = 28.9784
    utc_offset_hours: float | None = None  # None → sistemin yerel saat dilimi

    @classmethod
    def from_env(cls) -> SettingsData:
        env = os.environ
        return cls(
            home_name=env.get("SMARTHOME_HOME_NAME", cls.home_name),
            db_path=env.get("SMARTHOME_DB", cls.db_path),
            simulation=_bool(env.get("SMARTHOME_SIMULATION", "1")),
            tick_seconds=float(env.get("SMARTHOME_TICK_SECONDS", cls.tick_seconds)),
            tariff_per_kwh=float(env.get("SMARTHOME_TARIFF", cls.tariff_per_kwh)),
            security_pin=env.get("SMARTHOME_PIN", cls.security_pin),
            admin_token=env.get("SMARTHOME_ADMIN_TOKEN", cls.admin_token),
            seed=_bool(env.get("SMARTHOME_SEED", "1")),
            exit_delay_seconds=int(env.get("SMARTHOME_EXIT_DELAY", cls.exit_delay_seconds)),
            entry_delay_seconds=int(env.get("SMARTHOME_ENTRY_DELAY", cls.entry_delay_seconds)),
            sensor_timeout_seconds=int(env.get("SMARTHOME_SENSOR_TIMEOUT", cls.sensor_timeout_seconds)),
            token_ttl_days=int(env.get("SMARTHOME_TOKEN_TTL_DAYS", cls.token_ttl_days)),
            auto_arm=_bool(env.get("SMARTHOME_AUTO_ARM", "1")),
            plugins=env.get("SMARTHOME_PLUGINS", ""),
            latitude=float(env.get("SMARTHOME_LATITUDE", cls.latitude)),
            longitude=float(env.get("SMARTHOME_LONGITUDE", cls.longitude)),
            utc_offset_hours=float(env["SMARTHOME_UTC_OFFSET"]) if env.get("SMARTHOME_UTC_OFFSET") else None,
        )


class Settings(metaclass=SingletonMeta):
    def __init__(self) -> None:
        self._data = SettingsData.from_env()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._data, name)

    @property
    def data(self) -> SettingsData:
        return self._data

    def override(self, **changes: Any) -> Settings:
        valid = {f.name for f in fields(SettingsData)}
        unknown = set(changes) - valid
        if unknown:
            raise AttributeError(f"Bilinmeyen ayar(lar): {', '.join(sorted(unknown))}")
        self._data = replace(self._data, **changes)
        return self

    @classmethod
    def reset(cls) -> None:
        SingletonMeta._instances.pop(cls, None)
