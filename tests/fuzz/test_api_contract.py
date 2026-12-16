"""API sözleşme fuzzing'i — Schemathesis.

OpenAPI şemasındaki **her** işlem için Hypothesis ile istek üretilir:

* **Pozitif mod:** şemaya uyan rastgele girdiler → sunucu asla 5xx dönmemeli.
* **Negatif mod:** şemayı bilerek ihlal eden girdiler (yanlış tip, eksik
  alan, aralık dışı) → sunucu 5xx dönmemeli **ve** isteği reddetmeli
  (4xx). Şemayı ihlal eden bir isteğin 2xx ile kabul edilmesi, belgelenmemiş
  bir girdi biçimi demektir.

Bu paket ilk çalıştırmada iki sınıf sözleşme ihlali buldu (ADR-0024):
tarih parametrelerinin sayı kabul etmesi ve gövdedeki boolean'ların 0/1
kabul etmesi.

Örnek sayısı ``SMARTHOME_FUZZ_EXAMPLES`` ile ayarlanır (varsayılan 8; CI'daki
fuzz işi 50 ile koşar).
"""

from __future__ import annotations

import os

import pytest

schemathesis = pytest.importorskip("schemathesis")

from hypothesis import HealthCheck, given, settings  # noqa: E402
from hypothesis.errors import Unsatisfiable  # noqa: E402
from schemathesis import GenerationMode  # noqa: E402
from schemathesis.checks import negative_data_rejection, not_a_server_error  # noqa: E402

from smarthome.api.app import create_app  # noqa: E402
from smarthome.infrastructure.config import SettingsData  # noqa: E402
from smarthome.infrastructure.container import build_container  # noqa: E402

pytestmark = pytest.mark.fuzz

EXAMPLES = int(os.environ.get("SMARTHOME_FUZZ_EXAMPLES", "8"))
AUTH = {"Authorization": "Bearer admin-token"}


def _schema():
    container = build_container(SettingsData(simulation=False, exit_delay_seconds=0, entry_delay_seconds=0))
    return schemathesis.openapi.from_asgi("/openapi.json", create_app(container, start_simulation=False))


def _operations() -> list[tuple[str, str, bool]]:
    ops = []
    for result in _schema().get_all_operations():
        op = result.ok()
        has_inputs = bool(op.path_parameters or op.query or op.headers or op.body)
        ops.append((op.method.upper(), op.path, has_inputs))
    return ops


OPERATIONS = _operations()


def _run(method: str, path: str, mode: GenerationMode, checks: list) -> None:
    op = _schema()[path][method]  # her işlem için taze uygulama: hız sınırı/kilit durumu taşınmaz

    @given(case=op.as_strategy(generation_mode=mode))
    @settings(max_examples=EXAMPLES, deadline=None, database=None, suppress_health_check=list(HealthCheck))
    def check(case):
        case.call_and_validate(headers=AUTH, checks=checks)

    try:
        check()
    except Unsatisfiable:
        # ör. yalnızca serbest metin yol parametresi olan işlem: şemayı ihlal eden girdi üretilemez
        pytest.skip("Bu işlemin şeması ihlal edilebilir bir girdi içermiyor")


def test_schema_covers_the_whole_api():
    paths = {p for _, p, _ in OPERATIONS}
    assert len(OPERATIONS) >= 70
    for expected in ("/api/devices/{device_id}/control", "/api/time-travel", "/api/audit", "/api/energy/budget"):
        assert expected in paths


@pytest.mark.parametrize(("method", "path"), [(m, p) for m, p, _ in OPERATIONS], ids=lambda v: str(v))
def test_valid_input_never_causes_server_error(method, path):
    _run(method, path, GenerationMode.POSITIVE, [not_a_server_error])


@pytest.mark.parametrize(
    ("method", "path"), [(m, p) for m, p, has_inputs in OPERATIONS if has_inputs], ids=lambda v: str(v)
)
def test_invalid_input_is_rejected(method, path):
    _run(method, path, GenerationMode.NEGATIVE, [not_a_server_error, negative_data_rejection])
