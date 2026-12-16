"""Geçiş servisi — etkin yumuşak geçişleri her saniye ilerletir.

* Aynı cihaz/öznitelik için yeni geçiş eskisini **değiştirir** (son söz geçer).
* Kullanıcı geçiş sürerken cihazı elle değiştirirse geçiş **iptal edilir**:
  her tick'te cihazın değeri servisin en son yazdığı değerle karşılaştırılır;
  farklıysa (ya da lamba elle kapatıldıysa) bu bir insan müdahalesidir.
  ("Uyandırma ışığı yanarken lambayı kısan kişiyle inatlaşma.")
  Olaylara abone olmak yerine karşılaştırma yapılır, çünkü EventBus kuyruk
  tabanlıdır: servisin kendi yazdığı değişiklik olayları, yazma bittikten
  sonra teslim edilir ve bayrakla ayırt edilemez.
* Geçişler ``KeyValueStore``'da kalıcıdır; yeniden başlatma yarıda kalan
  geçişi doğru noktadan sürdürür (değer zamandan hesaplandığı için).
* Işığı kapalıyken parlaklık geçişi başlatmak önce lambayı geçişin başlangıç
  değeriyle açar (ör. %1'den başlayan uyandırma).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from smarthome.application.devices import DeviceService
from smarthome.application.ports import KeyValueStore
from smarthome.domain.exceptions import InvalidValueError, SmartHomeError
from smarthome.domain.transition import CURVES, MAX_DURATION_SECONDS, Transition


class TransitionService:
    NAMESPACE = "transitions"

    def __init__(
        self,
        devices: DeviceService,
        store: KeyValueStore,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._devices, self._store, self._clock = devices, store, clock
        self._active: dict[str, Transition] = {
            key: Transition.from_dict(data) for key, data in store.all(self.NAMESPACE).items()
        }
        self._last_written: dict[str, float] = {}
        self.cancelled: list[str] = []  # elle müdahaleyle iptal edilenler (gözlem/test için)

    @staticmethod
    def _key(device_id: str, attribute: str) -> str:
        return f"{device_id}:{attribute}"

    # ---------------------------------------------------------------- komut
    def start(
        self,
        device_id: str,
        target: float,
        duration_seconds: int,
        attribute: str = "brightness",
        curve: str | None = None,
        start_value: float | None = None,
    ) -> dict:
        device = self._devices.get(device_id)
        spec = device.ATTRIBUTES.get(attribute)
        if spec is None or spec.kind not in (int, float) or not spec.writable:
            raise InvalidValueError(f"{device_id}.{attribute} yumuşak geçişe uygun sayısal bir öznitelik değil")
        if not 0 <= duration_seconds <= MAX_DURATION_SECONDS:
            raise InvalidValueError(f"Süre 0-{MAX_DURATION_SECONDS} saniye olmalı")
        curve = curve or ("perceptual" if attribute == "brightness" else "linear")
        if curve not in CURVES:
            raise InvalidValueError(f"Eğri şunlardan biri olmalı: {', '.join(CURVES)}")
        target = spec.coerce(attribute, target)

        if start_value is not None:
            begin = spec.coerce(attribute, start_value)
        elif attribute == "brightness" and not device.get("power"):
            begin = spec.minimum or 1  # kapalı lamba en kısık seviyeden başlar
        else:
            begin = device.get(attribute)
        if attribute == "brightness" and target > 0:
            begin = max(begin, 1)  # Light: 0 parlaklık lambayı kapatır

        transition = Transition(
            device_id,
            attribute,
            float(begin),
            float(target),
            self._clock(),
            duration_seconds,
            curve,
            as_int=spec.kind is int,
        )
        key = self._key(device_id, attribute)
        self._active[key] = transition
        self._store.put(self.NAMESPACE, key, transition.to_dict())
        self._write(transition, transition.value_at(self._clock()))
        if transition.done(self._clock()):
            self._finish(key)
        return transition.to_dict()

    def cancel(self, device_id: str, attribute: str = "brightness") -> bool:
        return self._finish(self._key(device_id, attribute))

    def list(self) -> list[dict]:
        now = self._clock()
        return [
            {**t.to_dict(), "current": t.value_at(now), "progress": round(t.progress(now), 3)}
            for t in self._active.values()
        ]

    # ------------------------------------------------------------- çalışma
    def tick(self) -> None:
        now = self._clock()
        for key, transition in list(self._active.items()):
            if self._overridden(key, transition):
                self._finish(key)
                self.cancelled.append(key)
                continue
            try:
                self._write(transition, transition.value_at(now))
            except SmartHomeError:
                self._finish(key)  # cihaz silindi / çevrimdışı → geçiş biter
                continue
            if transition.done(now):
                self._finish(key)

    def _overridden(self, key: str, transition: Transition) -> bool:
        last = self._last_written.get(key)
        if last is None:
            return False
        try:
            device = self._devices.get(transition.device_id)
        except SmartHomeError:
            return False  # tick() içindeki yazma hatası geçişi bitirir
        if transition.attribute == "brightness" and last > 0 and not device.get("power"):
            return True  # elle kapatıldı
        return device.get(transition.attribute) != last

    def _write(self, transition: Transition, value: float) -> None:
        key = self._key(transition.device_id, transition.attribute)
        device = self._devices.get(transition.device_id)
        lamp_off = transition.attribute == "brightness" and value > 0 and not device.get("power")
        if lamp_off and device.get("brightness") == value:
            self._devices.set_attribute(transition.device_id, "power", True)
        if lamp_off or device.get(transition.attribute) != value:
            # Light kancası: parlaklık > 0 lambayı açar, 0 kapatır
            self._devices.set_attribute(transition.device_id, transition.attribute, value)
        self._last_written[key] = value

    def _finish(self, key: str) -> bool:
        self._last_written.pop(key, None)
        existed = self._active.pop(key, None) is not None
        self._store.remove(self.NAMESPACE, key)
        return existed
