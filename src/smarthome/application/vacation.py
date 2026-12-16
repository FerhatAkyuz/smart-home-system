"""Tatil modu servisi — varlık simülasyonu.

Etkinken her dakika (``ClockTicked``) günün planına bakar ve ışıkları
yakar/söndürür. Akşam penceresi **gün batımında** başlar (güneş bilgisi
yoksa 18:30) ve ayarlanan saatte (varsayılan 23:30) biter.

Kullanıcının elle yaktığı ışıklara dokunulmaz: servis yalnızca **kendi
yaktığı** ışıkları söndürür (``managed`` kümesi). Mod kapatılınca kendi
yaktığı ışıkları söndürerek evi temiz bırakır.

``only_when_away`` açıksa (varsayılan) yalnızca ev boşken çalışır; böylece
tatil modu açık unutulsa bile eve dönen kişinin ışıkları oynamaz.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from smarthome.application.devices import DeviceService
from smarthome.application.event_bus import EventBus
from smarthome.application.ports import KeyValueStore
from smarthome.domain.events import ClockTicked, DomainEvent
from smarthome.domain.exceptions import InvalidValueError, SmartHomeError
from smarthome.domain.vacation import Interval, desired_on, parse_hhmm, plan_evening

DEFAULT_START = "18:30"


class VacationService:
    NAMESPACE = "vacation"
    KEY = "config"

    def __init__(
        self,
        devices: DeviceService,
        store: KeyValueStore,
        bus: EventBus,
        occupied: Callable[[], bool] = lambda: False,
        clock: Callable[[], datetime] = datetime.now,
        sunset_minute: Callable[[str], int | None] = lambda day: None,
    ) -> None:
        self._devices, self._store, self._occupied, self._clock = devices, store, occupied, clock
        self._sunset_minute = sunset_minute
        saved = store.get(self.NAMESPACE, self.KEY) or {}
        self.enabled: bool = bool(saved.get("enabled", False))
        self.end: str = saved.get("end", "23:30")
        self.lights: list[str] | None = saved.get("lights")
        self.only_when_away: bool = bool(saved.get("only_when_away", True))
        self._managed: set[str] = set(saved.get("managed", []))
        bus.subscribe(ClockTicked.TOPIC, self._on_tick)

    # ---------------------------------------------------------------- ayar
    def configure(
        self,
        enabled: bool,
        end: str | None = None,
        lights: list[str] | None = None,
        only_when_away: bool | None = None,
    ) -> dict:
        if end is not None:
            try:
                minute = parse_hhmm(end)
            except ValueError:
                raise InvalidValueError("Bitiş saati SS:DD olmalı") from None
            if not 0 <= minute < 24 * 60:
                raise InvalidValueError("Bitiş saati SS:DD olmalı")
            self.end = end
        if lights is not None:
            for device_id in lights:
                device = self._devices.get(device_id)  # yoksa DEVICE_NOT_FOUND
                if device.type.value != "light":
                    raise InvalidValueError(f"{device_id} bir ışık değil")
            self.lights = lights or None
        if only_when_away is not None:
            self.only_when_away = only_when_away
        self.enabled = enabled
        if not enabled:
            self._release_all()
        self._save()
        return self.status()

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "end": self.end,
            "lights": self._light_ids(),
            "only_when_away": self.only_when_away,
            "managed": sorted(self._managed),
        }

    def plan(self, day: str | None = None, window_start: int | None = None) -> dict:
        """Belirtilen gün (varsayılan bugün) için planı döndürür — arayüzde zaman çizelgesi."""
        day = day or self._clock().date().isoformat()
        start = window_start if window_start is not None else self._window_start(day)
        end = parse_hhmm(self.end)
        plan = plan_evening(day, self._light_ids(), start, end) if start < end else {}
        return {
            "date": day,
            "window": {"start": f"{start // 60:02d}:{start % 60:02d}", "end": self.end},
            "lights": {d: [i.to_dict() for i in intervals] for d, intervals in plan.items()},
        }

    # ------------------------------------------------------------- çalışma
    def _on_tick(self, event: DomainEvent) -> None:
        if not isinstance(event, ClockTicked) or not self.enabled:
            return
        minute = parse_hhmm(event.hhmm)
        day = event.date or self._clock().date().isoformat()
        start = self._window_start(day)
        end = parse_hhmm(self.end)
        if self.only_when_away and self._occupied():
            self._release_all()
            return
        plan: dict[str, list[Interval]] = plan_evening(day, self._light_ids(), start, end) if start < end else {}
        self._apply(desired_on(plan, minute))

    def _apply(self, wanted: set[str]) -> None:
        changed = False
        for device_id in sorted(wanted - self._managed):
            device = self._devices.get(device_id)
            if not device.online or device.get("power"):
                continue  # kapalı/çevrimdışı ya da zaten elle yakılmış → dokunma
            self._devices.set_attribute(device_id, "power", True)
            self._managed.add(device_id)
            changed = True
        for device_id in sorted(self._managed - wanted):
            self._switch_off(device_id)
            changed = True
        if changed:
            self._save()

    def _release_all(self) -> None:
        if not self._managed:
            return
        for device_id in sorted(self._managed):
            self._switch_off(device_id)
        self._save()

    def _switch_off(self, device_id: str) -> None:
        self._managed.discard(device_id)
        try:
            device = self._devices.get(device_id)
            if device.online and device.get("power"):
                self._devices.set_attribute(device_id, "power", False)
        except SmartHomeError:
            pass  # cihaz silinmiş/çevrimdışı olabilir; plan bozulmamalı

    # ------------------------------------------------------------ yardımcı
    def _light_ids(self) -> list[str]:
        if self.lights:
            return list(self.lights)
        return [d.id for d in self._devices.list(device_type="light")]

    def _window_start(self, day: str) -> int:
        """Pencere gün batımında başlar; kutup/konumsuz durumda 18:30."""
        sunset = self._sunset_minute(day)
        return sunset if sunset is not None and 0 <= sunset < 24 * 60 else parse_hhmm(DEFAULT_START)

    def _save(self) -> None:
        self._store.put(
            self.NAMESPACE,
            self.KEY,
            {
                "enabled": self.enabled,
                "end": self.end,
                "lights": self.lights,
                "only_when_away": self.only_when_away,
                "managed": sorted(self._managed),
            },
        )
