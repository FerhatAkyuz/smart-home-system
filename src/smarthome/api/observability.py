"""Gözlemlenebilirlik: Prometheus metrikleri, istek kimliği ve erişim günlüğü.

Harici bağımlılık eklemeden Prometheus **metin formatı** (exposition format
0.0.4) üretilir; ``GET /api/metrics`` Prometheus/Grafana tarafından
doğrudan kazınabilir (scrape).

Üç tür sinyal toplanır:

* **HTTP (RED metrikleri):** istek sayısı (Rate), hata oranı (Errors),
  gecikme histogramı (Duration) — rota şablonu bazında (``/api/devices/{device_id}``),
  böylece kardinalite patlamaz.
* **Domain:** konu bazında olay sayısı, kural çalışmaları, zamanlayıcı
  işleri, EventBus hataları.
* **Anlık durum (gauge):** çevrimiçi cihaz, anlık güç, bugünkü kWh, alarm
  modu, okunmamış bildirim, bağlı WebSocket istemcisi.

Her yanıta ``X-Request-ID`` eklenir (istemci gönderdiyse aynısı); erişim
günlüğü bu kimlikle yazılır → bir hatayı günlükte uçtan uca izlemek kolaylaşır.
"""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from fastapi import Request, Response

from smarthome.domain.events import DomainEvent

if TYPE_CHECKING:  # pragma: no cover
    from smarthome.infrastructure.container import Container

access_log = logging.getLogger("smarthome.access")

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5)
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

Labels = tuple[tuple[str, str], ...]


def _fmt_labels(labels: Labels) -> str:
    if not labels:
        return ""
    inner = ",".join(f'{k}="{v.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"' for k, v in labels)
    return "{" + inner + "}"


class MetricsRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, dict[Labels, float]] = defaultdict(lambda: defaultdict(float))
        self._hist_counts: dict[Labels, list[int]] = defaultdict(lambda: [0] * (len(LATENCY_BUCKETS) + 1))
        self._hist_sum: dict[Labels, float] = defaultdict(float)
        self._help: dict[str, str] = {}

    def inc(self, name: str, help_text: str, value: float = 1.0, **labels: str) -> None:
        with self._lock:
            self._help[name] = help_text
            self._counters[name][tuple(sorted(labels.items()))] += value

    def observe_latency(self, seconds: float, **labels: str) -> None:
        key = tuple(sorted(labels.items()))
        with self._lock:
            self._hist_counts[key][bisect_left(LATENCY_BUCKETS, seconds)] += 1
            self._hist_sum[key] += seconds

    def counter_value(self, name: str, **labels: str) -> float:
        return self._counters.get(name, {}).get(tuple(sorted(labels.items())), 0.0)

    def render(self, gauges: Iterable[tuple[str, str, float, Labels]]) -> str:
        lines: list[str] = []
        with self._lock:
            for name, series in sorted(self._counters.items()):
                lines += [f"# HELP {name} {self._help[name]}", f"# TYPE {name} counter"]
                lines += [f"{name}{_fmt_labels(lbl)} {val:g}" for lbl, val in sorted(series.items())]
            if self._hist_counts:
                name = "smarthome_http_request_duration_seconds"
                lines += [f"# HELP {name} HTTP istek süresi", f"# TYPE {name} histogram"]
                for lbl, counts in sorted(self._hist_counts.items()):
                    cumulative = 0
                    for bound, count in zip((*LATENCY_BUCKETS, float("inf")), counts, strict=True):
                        cumulative += count
                        le = "+Inf" if bound == float("inf") else f"{bound:g}"
                        lines.append(f"{name}_bucket{_fmt_labels((*lbl, ('le', le)))} {cumulative}")
                    lines.append(f"{name}_sum{_fmt_labels(lbl)} {self._hist_sum[lbl]:.6f}")
                    lines.append(f"{name}_count{_fmt_labels(lbl)} {cumulative}")
        seen: set[str] = set()
        for name, help_text, value, labels in gauges:
            if name not in seen:
                lines += [f"# HELP {name} {help_text}", f"# TYPE {name} gauge"]
                seen.add(name)
            lines.append(f"{name}{_fmt_labels(labels)} {value:g}")
        return "\n".join(lines) + "\n"


def subscribe_domain_metrics(registry: MetricsRegistry, container: Container) -> None:
    def on_event(event: DomainEvent) -> None:
        registry.inc("smarthome_events_total", "Yayınlanan domain olayları", topic=event.topic)

    container.bus.subscribe("*", on_event)


def collect_gauges(container: Container, ws_clients: Callable[[], int]):
    devices = container.devices.list()
    yield "smarthome_devices", "Kayıtlı cihaz sayısı", len(devices), ()
    yield "smarthome_devices_online", "Çevrimiçi cihaz sayısı", sum(d.online for d in devices), ()
    yield "smarthome_power_watts", "Anlık toplam güç (W)", sum(d.power_consumption_watts() for d in devices), ()
    meter = container.energy.meter
    if meter is not None:
        yield "smarthome_energy_today_kwh", "Bugün ölçülen enerji (kWh)", round(meter.today_kwh(), 6), ()
        yield "smarthome_energy_total_kwh", "Toplam ölçülen enerji (kWh)", round(meter.total_kwh(), 6), ()
    mode = container.security.system.mode.value
    for m in ("disarmed", "arming", "armed_home", "armed_away", "pending", "triggered"):
        yield "smarthome_security_mode", "Alarm modu (1=aktif)", 1.0 if m == mode else 0.0, (("mode", m),)
    yield "smarthome_notifications_unread", "Okunmamış bildirim", container.notifications.unread_count(), ()
    yield "smarthome_rules_fired_total", "Toplam kural çalışması", len(container.engine.log), ()
    yield "smarthome_timers_pending", "Bekleyen zamanlayıcı", len(container.scheduler.pending()), ()
    yield "smarthome_scheduler_failures", "Başarısız zamanlanmış iş", container.scheduler.failures, ()
    yield "smarthome_eventbus_handler_errors", "EventBus işleyici hataları", len(container.bus.errors), ()
    yield "smarthome_websocket_clients", "Bağlı WebSocket istemcisi", ws_clients(), ()


def make_request_middleware(registry: MetricsRegistry):
    async def middleware(request: Request, call_next) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex[:16]
        request.state.request_id = request_id
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            elapsed = time.perf_counter() - started
            route = request.scope.get("route")
            path = getattr(route, "path", None) or ("static" if request.url.path.startswith("/static") else "other")
            if path != "/api/metrics":
                registry.inc(
                    "smarthome_http_requests_total",
                    "HTTP istekleri",
                    method=request.method,
                    route=path,
                    status=str(status),
                )
                registry.observe_latency(elapsed, route=path)
            access_log.info(
                "request_id=%s method=%s path=%s status=%s duration_ms=%.1f",
                request_id,
                request.method,
                request.url.path,
                status,
                elapsed * 1000,
            )
        response.headers["X-Request-ID"] = request_id
        response.headers["Server-Timing"] = f"app;dur={elapsed * 1000:.1f}"
        return response

    return middleware
