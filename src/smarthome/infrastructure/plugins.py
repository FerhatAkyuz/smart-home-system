"""Eklenti (plugin) mimarisi — çekirdeğe dokunmadan yeni cihaz türleri.

Bir eklenti, Python paketleme standardı olan **entry point** ile kendini
duyurur (``pyproject.toml``)::

    [project.entry-points."smarthome.plugins"]
    air_purifier = "smarthome_air_purifier:register"

Kurulduğunda (``pip install``) uygulama açılışta onu bulur ve ``register``
fonksiyonunu bir ``PluginRegistrar`` ile çağırır. Geliştirme sırasında paket
kurmadan denemek için ``SMARTHOME_PLUGINS="modül:fonksiyon,..."``.

Güvenlik ve sağlamlık kuralları:

* **Sürüm sözleşmesi:** eklenti modülü ``SMARTHOME_PLUGIN_API = 1`` bildirmek
  zorundadır; farklı sürüm "uyumsuz" olarak yüklenmez.
* **Atomik kayıt:** ``register`` sırasında yapılan kayıtlar önce toplanır,
  fonksiyon hatasız biterse topluca uygulanır. Yarım kalmış eklenti
  çekirdeği kirletmez.
* **İzolasyon:** bir eklentinin hatası uygulamanın açılmasını engellemez;
  durum ``/api/plugins`` üzerinden görülür.
* **Yerleşik türler ezilemez:** eklenti ``light`` gibi çekirdek türleri
  değiştiremez (sessiz davranış değişikliği olmaz).

Not: Eklentiler uygulama ile aynı süreçte, aynı yetkiyle çalışır — yalnızca
güvenilen paketler kurulmalıdır (bkz. ADR-0026).
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from importlib.metadata import EntryPoint, entry_points
from typing import Any

from smarthome.domain.devices.base import Device, DeviceKind, DeviceType
from smarthome.infrastructure.factory import GENERIC, DeviceFactory

logger = logging.getLogger(__name__)

PLUGIN_API_VERSION = 1
ENTRY_POINT_GROUP = "smarthome.plugins"


class PluginError(Exception):
    pass


@dataclass
class PluginInfo:
    name: str
    source: str  # "entry_point" | "env"
    target: str
    status: str = "ok"  # "ok" | "error" | "incompatible"
    version: str | None = None
    device_types: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        return dict(self.__dict__)


class PluginRegistrar:
    """Eklentilere verilen dar arayüz (yalnızca izin verilen işlemler)."""

    api_version = PLUGIN_API_VERSION

    def __init__(self, factory: DeviceFactory, builtin_types: set[str]) -> None:
        self._factory = factory
        self._builtin = builtin_types
        self._pending: list[tuple[str, type[Device], str]] = []

    def register_device_type(self, cls: type[Device], vendor: str = GENERIC) -> None:
        if not (isinstance(cls, type) and issubclass(cls, Device)):
            raise PluginError(f"{cls!r} bir Device alt sınıfı değil")
        kind = getattr(cls, "TYPE", None)
        if not isinstance(kind, DeviceKind):
            raise PluginError(f"{cls.__name__}.TYPE bir DeviceKind üyesi olmalı")
        if kind.value in self._builtin:
            raise PluginError(f"Yerleşik '{kind.value}' türü eklenti tarafından değiştirilemez")
        if not cls.ATTRIBUTES:
            raise PluginError(f"{cls.__name__} en az bir öznitelik (ATTRIBUTES) tanımlamalı")
        if self._factory.is_registered(kind, vendor) or any(
            p[0] == kind.value and p[2] == vendor for p in self._pending
        ):
            raise PluginError(f"'{kind.value}' ({vendor}) zaten kayıtlı")
        self._pending.append((kind.value, cls, vendor))

    def commit(self) -> list[str]:
        for type_key, cls, vendor in self._pending:
            self._factory.register(type_key, cls, vendor)
        return sorted({t for t, _, _ in self._pending})


def _check_api(module_name: str) -> None:
    module = importlib.import_module(module_name)
    declared = getattr(module, "SMARTHOME_PLUGIN_API", None)
    if declared != PLUGIN_API_VERSION:
        raise _Incompatible(f"Eklenti API sürümü {declared!r}, beklenen {PLUGIN_API_VERSION}")


class _Incompatible(Exception):
    pass


def _load_one(info: PluginInfo, loader: Callable[[], Any], module_name: str, factory: DeviceFactory) -> PluginInfo:
    builtin = {t.value for t in DeviceType}
    try:
        _check_api(module_name)
        register = loader()
        if not callable(register):
            raise PluginError(f"{info.target} çağrılabilir bir register fonksiyonu değil")
        registrar = PluginRegistrar(factory, builtin)
        register(registrar)
        info.device_types = registrar.commit()
        info.version = getattr(importlib.import_module(module_name), "__version__", None)
    except _Incompatible as exc:
        info.status, info.error = "incompatible", str(exc)
    except Exception as exc:
        info.status, info.error = "error", f"{type(exc).__name__}: {exc}"
        logger.warning("Eklenti yüklenemedi (%s): %s", info.name, info.error)
    return info


def _from_spec(spec: str) -> tuple[str, Callable[[], Any]]:
    module_name, _, attr = spec.strip().partition(":")
    if not module_name or not attr:
        raise PluginError(f"Eklenti tanımı 'modül:fonksiyon' biçiminde olmalı: {spec!r}")
    return module_name, lambda: getattr(importlib.import_module(module_name), attr)


def load_plugins(
    factory: DeviceFactory,
    specs: Iterable[str] = (),
    discovered: Iterable[EntryPoint] | None = None,
) -> list[PluginInfo]:
    """Entry point'lerden ve ``specs`` listesinden eklentileri yükler."""
    results: list[PluginInfo] = []
    eps = list(discovered) if discovered is not None else list(entry_points(group=ENTRY_POINT_GROUP))
    for ep in eps:
        info = PluginInfo(name=ep.name, source="entry_point", target=ep.value)
        results.append(_load_one(info, ep.load, ep.module, factory))
    for spec in specs:
        if not spec.strip():
            continue
        try:
            module_name, loader = _from_spec(spec)
        except PluginError as exc:
            results.append(PluginInfo(name=spec, source="env", target=spec, status="error", error=str(exc)))
            continue
        info = PluginInfo(name=module_name.rsplit(".", 1)[-1], source="env", target=spec.strip())
        results.append(_load_one(info, loader, module_name, factory))
    return results
