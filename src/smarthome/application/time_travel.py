"""Zamanda yolculuk — "dün gece 23:00'te ev nasıldı?"

Olay deposu, her durum değişikliğini **eski ve yeni değeriyle** saklar
(``DeviceStateChanged.old_value``). Bu yüzden geçmişteki bir anı kurmak için
ayrı anlık görüntülere (snapshot) gerek yoktur: **bugünkü durumdan başlayıp**
T anından sonraki olaylar *sondan başa* geri sarılır (ters oynatma).

    şimdiki durum ──(olay_n⁻¹)──(olay_n-1⁻¹)── … ──(olay_k⁻¹)──► T anındaki durum

Geri sarılabilen olaylar:

* ``device.state_changed``         → öznitelik ``old_value``'ya döner
* ``device.connectivity_changed``  → çevrimiçi bilgisi tersine döner
* ``device.registered`` (T'den sonra) → cihaz T anında **yoktu**
* ``device.removed`` (T'den sonra)    → cihaz vardı ama durumu bilinmiyor
* ``security.mode_changed`` / ``energy.mode_changed`` → ``old_mode``
* ``presence.changed`` → kişinin evde bilgisi tersine döner

Depo budandıysa (``oldest_at > T``) sonuç **eksik** işaretlenir; sistem
yanlış ama kendinden emin bir cevap vermez.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from smarthome.application.devices import DeviceService
from smarthome.application.ports import EventStore
from smarthome.domain.exceptions import InvalidValueError

REVERSIBLE_PREFIXES = ("device.", "security.mode_changed", "energy.mode_changed", "presence.changed")
MAX_EVENTS = 200_000


def to_utc(moment: datetime) -> datetime:
    """Saat dilimsiz zamanı sunucunun yerel saati kabul eder."""
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return moment.astimezone(UTC)


class TimeTravelService:
    def __init__(
        self,
        store: EventStore,
        devices: DeviceService,
        security_mode: Callable[[], str],
        energy_mode: Callable[[], str],
        presence: Callable[[], dict[str, bool]] = dict,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store, self._devices = store, devices
        self._security_mode, self._energy_mode, self._presence = security_mode, energy_mode, presence
        self._now = now

    def state_at(self, at: datetime) -> dict:
        at_utc = to_utc(at)
        if at_utc > to_utc(self._now()):
            raise InvalidValueError("Gelecekteki bir an sorgulanamaz")

        devices: dict[str, dict[str, Any]] = {
            d.id: {"name": d.name, "type": d.type.value, "online": d.online, "state": copy.deepcopy(d.state)}
            for d in self._devices.list()
        }
        current = copy.deepcopy(devices)
        security, energy = self._security_mode(), self._energy_mode()
        presence = dict(self._presence())
        absent: set[str] = set()
        unknown: set[str] = set()

        events = self._store.query(limit=MAX_EVENTS, since=at_utc)  # en yeniden eskiye
        reverted = 0
        for e in events:
            topic = e["topic"]
            if not topic.startswith(REVERSIBLE_PREFIXES):
                continue
            device_id: str = e.get("device_id") or ""
            if topic == "device.state_changed" and device_id in devices:
                devices[device_id]["state"][e["attribute"]] = e["old_value"]
            elif topic == "device.connectivity_changed" and device_id in devices:
                devices[device_id]["online"] = not e["online"]
            elif topic == "device.registered":
                absent.add(device_id)
            elif topic == "device.removed":
                unknown.add(device_id)
                absent.discard(device_id)
            elif topic == "security.mode_changed":
                security = e["old_mode"]
            elif topic == "energy.mode_changed":
                energy = e["old_mode"]
            elif topic == "presence.changed":
                presence[e["user_id"]] = not e["home"]
            else:
                continue
            reverted += 1

        for device_id in absent:
            devices.pop(device_id, None)
        oldest = self._store.oldest_at()
        complete = oldest is not None and oldest <= at_utc.isoformat()
        return {
            "at": at_utc.isoformat(),
            "complete": complete,
            "note": None
            if complete
            else "Olay geçmişi bu ana kadar uzanmıyor (budanmış veya sistem kapalıydı); "
            "sonuç yalnızca kayıtlı olaylara dayanır.",
            "events_reverted": reverted,
            "security_mode": security,
            "energy_mode": energy,
            "presence": presence,
            "devices": devices,
            "removed_since": sorted(unknown),
            "changes": self._diff(devices, current),
        }

    @staticmethod
    def _diff(past: dict, now: dict) -> list[dict]:
        """T anı ile şimdi arasında farklı olan öznitelikler."""
        changes = []
        for device_id, then in past.items():
            if device_id not in now:
                continue
            for attr, old in then["state"].items():
                new = now[device_id]["state"].get(attr)
                if old != new:
                    changes.append(
                        {"device_id": device_id, "name": then["name"], "attribute": attr, "then": old, "now": new}
                    )
        return changes
