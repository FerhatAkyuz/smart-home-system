"""Ev simülatörü.

Gerçek donanım olmadan sistemi canlı göstermek için her *tick*'te:

* Oda sıcaklığını basit bir termal modelle günceller (termostat ısıtıyorsa
  yükselir, soğutuyorsa düşer, kapalıysa dış ortama doğru kayar),
* Hareket ve kapı/pencere sensörlerine rastgele olay üretir,
* Açık prizlerin yükünü dalgalandırır, kilit pillerini yavaşça tüketir,
* Dakika değiştiğinde ``ClockTicked`` yayınlar (zaman tetikli kurallar),
* Enerji tüketiminden örnek alır (grafik için).

Simülatör de yalnızca ``DeviceService`` portunu kullanır; yani gerçek bir
MQTT/Zigbee köprüsüyle yer değiştirebilir.
"""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime
from typing import Callable

from smarthome.application.devices import DeviceService
from smarthome.application.energy import EnergyManager
from smarthome.application.event_bus import EventBus
from smarthome.domain.devices import (
    ContactSensor,
    DoorLock,
    MotionSensor,
    SmartPlug,
    TemperatureSensor,
    Thermostat,
)
from smarthome.domain.events import ClockTicked
from smarthome.domain.exceptions import SmartHomeError

logger = logging.getLogger(__name__)


class HomeSimulator:
    OUTSIDE_TEMP = 8.0  # Aralık ayı, °C
    PLUG_PROFILES = {"tv": 120.0, "kettle": 2000.0, "camasir": 500.0, "bilgisayar": 180.0}

    def __init__(
        self,
        devices: DeviceService,
        energy: EnergyManager,
        bus: EventBus,
        seed: int | None = None,
        clock: Callable[[], datetime] = datetime.now,
        motion_probability: float = 0.06,
        contact_probability: float = 0.01,
    ) -> None:
        self._devices = devices
        self._energy = energy
        self._bus = bus
        self._rng = random.Random(seed)
        self._clock = clock
        self.motion_probability = motion_probability
        self.contact_probability = contact_probability
        self._last_minute: str | None = None
        self.ticks = 0
        self._task: asyncio.Task | None = None

    # ---------------------------------------------------------------- tick
    def tick(self) -> None:
        self.ticks += 1
        for step in (self._climate, self._motion, self._contacts, self._plugs, self._batteries):
            try:
                step()
            except SmartHomeError as exc:  # çevrimdışı cihaz vb. simülasyonu durdurmasın
                logger.debug("Simülasyon adımı atlandı: %s", exc)
        self._clock_tick()
        self._energy.sample()

    def _online(self, cls: type) -> list:
        return [d for d in self._devices.list() if isinstance(d, cls) and d.online]

    def _climate(self) -> None:
        thermostats = {t.room_id: t for t in self._online(Thermostat)}
        for sensor in self._online(TemperatureSensor):
            temp = sensor.get("temperature")
            thermo = thermostats.get(sensor.room_id)
            if thermo is not None and thermo.is_active:
                target = thermo.get("target_temperature")
                rate = 0.04 if thermo.get("mode") == "eco" else 0.08
                temp += rate if target > temp else -rate
            else:
                temp += (self.OUTSIDE_TEMP - temp) * 0.002  # ısı kaybı
            temp = round(temp + self._rng.uniform(-0.02, 0.02), 2)
            self._devices.report(sensor.id, "temperature", temp)
            humidity = min(100.0, max(20.0, sensor.get("humidity") + self._rng.uniform(-0.5, 0.5)))
            self._devices.report(sensor.id, "humidity", round(humidity, 1))
            if thermo is not None:
                self._devices.apply_internal(thermo.id, "update_current_temperature", temp)

    def _motion(self) -> None:
        for sensor in self._online(MotionSensor):
            if sensor.get("motion"):
                if self._rng.random() < 0.5:
                    self._devices.report(sensor.id, "motion", False)
            elif self._rng.random() < self.motion_probability:
                self._devices.report(sensor.id, "motion", True)

    def _contacts(self) -> None:
        for sensor in self._online(ContactSensor):
            if sensor.get("open"):
                if self._rng.random() < 0.6:
                    self._devices.report(sensor.id, "open", False)
            elif self._rng.random() < self.contact_probability:
                self._devices.report(sensor.id, "open", True)

    def _plugs(self) -> None:
        for plug in self._online(SmartPlug):
            base = next((w for key, w in self.PLUG_PROFILES.items() if key in plug.id), 60.0)
            load = round(base * self._rng.uniform(0.85, 1.15), 1) if plug.get("power") else 0.0
            self._devices.apply_internal(plug.id, "update_load", load)

    def _batteries(self) -> None:
        if self.ticks % 50:
            return
        for lock in self._online(DoorLock):
            self._devices.apply_internal(lock.id, "update_battery", max(5, lock.get("battery") - 1))

    def _clock_tick(self) -> None:
        now = self._clock()
        hhmm = now.strftime("%H:%M")
        if hhmm != self._last_minute:
            self._last_minute = hhmm
            self._bus.publish(ClockTicked(hhmm=hhmm, weekday=now.weekday()))

    # -------------------------------------------------------------- asyncio
    async def run(self, interval_seconds: float) -> None:
        logger.info("Simülatör başladı (%.1f sn aralık)", interval_seconds)
        while True:
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                logger.exception("Simülatör tick hatası")
            await asyncio.sleep(interval_seconds)

    def start(self, interval_seconds: float) -> asyncio.Task:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self.run(interval_seconds))
        return self._task

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
