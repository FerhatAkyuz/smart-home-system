"""Eski eklenti API sürümünü bildiren eklenti."""

SMARTHOME_PLUGIN_API = 0


def register(registrar):  # pragma: no cover - hiç çağrılmamalı
    raise AssertionError("uyumsuz eklenti çağrıldı")
