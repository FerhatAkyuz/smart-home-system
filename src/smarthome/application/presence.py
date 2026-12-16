"""Varlık servisi ve "son kişi çıktı" politikası.

``PresenceService`` hanenin durumunu ``KeyValueStore``'da kalıcı tutar
(yeniden başlatmada kim evde bilgisi kaybolmaz) ve alan olaylarını
``EventBus``'a yayınlar.

``AutoArmPolicy`` ayrı bir Observer'dır: ``HomeOccupancyChanged`` olayını
dinler ve

* ev boşalınca alarmı **dışarıda** moduna kurar (PIN gerekmez; çünkü
  insan değil sistem karar verir ve kurmak güvenliği *artırır*),
* ilk kişi gelince yalnızca kendi kurduğu/kurulabilecek ``ARMED_AWAY``
  modunu kapatır. Alarm çalıyorsa veya gece modundaysa dokunmaz.

Politikayı ayrı sınıf yapmak (Tek Sorumluluk), ayarlarla kapatılabilmesini
ve tek başına test edilebilmesini sağlar.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from smarthome.application.event_bus import EventBus
from smarthome.application.ports import KeyValueStore, UserRepository
from smarthome.application.security import SecurityService
from smarthome.domain.events import DomainEvent, HomeOccupancyChanged
from smarthome.domain.presence import Household, Resident


class PresenceService:
    NAMESPACE = "presence"

    def __init__(
        self,
        store: KeyValueStore,
        users: UserRepository,
        bus: EventBus,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._store, self._users, self._bus, self._clock = store, users, bus, clock
        self._household = Household([Resident.from_dict(d) for d in store.all(self.NAMESPACE).values()])
        self.sync_residents()

    @property
    def household(self) -> Household:
        return self._household

    @property
    def occupied(self) -> bool:
        return self._household.occupied

    def sync_residents(self) -> None:
        """Kullanıcı deposu ile haneyi eşitler (misafirler hane üyesi sayılmaz)."""
        known = set()
        for user in self._users.list():
            if user.role.value == "guest" or user.disabled:
                continue
            known.add(user.id)
            if user.id not in {r.user_id for r in self._household.residents}:
                resident = Resident(user.id, user.name, home=True, since=self._clock())
                self._household.add(resident)
                self._save(resident)
        for resident in self._household.residents:
            if resident.user_id not in known:
                self._household.remove(resident.user_id)
                self._store.remove(self.NAMESPACE, resident.user_id)

    def status(self) -> dict:
        return self._household.to_dict()

    def set(self, user_id: str, home: bool, source: str = "manual") -> dict:
        events = self._household.update(user_id, home, source, self._clock())
        if events:
            self._save(self._household.get(user_id))
            self._bus.publish_all(events)
        return self.status()

    def _save(self, resident: Resident) -> None:
        self._store.put(self.NAMESPACE, resident.user_id, resident.to_dict())


class AutoArmPolicy:
    """Ev boşalınca alarmı kurar, ilk gelen kişide kapatır."""

    def __init__(self, security: SecurityService, bus: EventBus, enabled: bool = True) -> None:
        self._security = security
        self.enabled = enabled
        self.last_action: str | None = None
        bus.subscribe(HomeOccupancyChanged.TOPIC, self._on_occupancy)

    def _on_occupancy(self, event: DomainEvent) -> None:
        if not self.enabled or not isinstance(event, HomeOccupancyChanged):
            return
        system = self._security.system
        if not event.occupied:
            changed = system.system_arm_away()
            self.last_action = "armed" if changed else None
        else:
            changed = system.system_disarm()
            self.last_action = "disarmed" if changed else None
        self._security.flush()
