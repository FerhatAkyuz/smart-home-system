"""Composition Root — Bağımlılık Enjeksiyonu (DI) burada yapılır.

Uygulamadaki tüm nesne grafiği **tek bir yerde** kurulur. Hiçbir sınıf
kendi bağımlılığını ``new``'lemez; hepsi kurucu (constructor) üzerinden
alınır. Bu sayede:

* Testlerde bellek içi repository'ler, sahte saat ve sabit tohumlu
  simülatör kolayca takılır,
* Kalıcılık SQLite ↔ bellek arasında tek satırla değiştirilir.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from smarthome.application.audit import AuditTrail
from smarthome.application.automation import ActionExecutor, RuleEngine, RuleService, RuleValidator
from smarthome.application.backup import BackupService
from smarthome.application.commands import CommandInvoker
from smarthome.application.devices import DeviceService, RoomService
from smarthome.application.energy import EnergyManager
from smarthome.application.energy.budget import EnergyBudgetService
from smarthome.application.energy.meter import EnergyMeter
from smarthome.application.event_bus import EventBus
from smarthome.application.event_log import EventLog
from smarthome.application.facade import SmartHomeFacade
from smarthome.application.health import DeviceHealthMonitor
from smarthome.application.notifications import (
    InboxHandler,
    NotificationService,
    QuietHoursFilter,
    build_default_chain,
)
from smarthome.application.ports import (
    DeviceRepository,
    EventStore,
    KeyValueStore,
    RoomRepository,
    UserRepository,
)
from smarthome.application.presence import AutoArmPolicy, PresenceService
from smarthome.application.scenes import SceneService
from smarthome.application.scheduler import Scheduler
from smarthome.application.security import SecurityService
from smarthome.application.sun import SunService
from smarthome.application.time_travel import TimeTravelService
from smarthome.application.transitions import TransitionService
from smarthome.application.vacation import VacationService
from smarthome.domain.events import DomainEvent, EnergyBudgetAlert
from smarthome.domain.security import SecuritySystem
from smarthome.infrastructure.channels import email_channel, push_channel, sms_channel
from smarthome.infrastructure.config import SettingsData
from smarthome.infrastructure.factory import DeviceFactory, default_factory
from smarthome.infrastructure.persistence.memory import (
    InMemoryDeviceRepository,
    InMemoryEventStore,
    InMemoryKeyValueStore,
    InMemoryRoomRepository,
    InMemoryUserRepository,
)
from smarthome.infrastructure.plugins import PluginInfo, load_plugins
from smarthome.infrastructure.simulation import HomeSimulator


@dataclass
class Container:
    settings: SettingsData
    bus: EventBus
    factory: DeviceFactory
    device_repo: DeviceRepository
    room_repo: RoomRepository
    user_repo: UserRepository
    store: KeyValueStore
    devices: DeviceService
    rooms: RoomService
    invoker: CommandInvoker
    scenes: SceneService
    rules: RuleService
    engine: RuleEngine
    energy: EnergyManager
    security: SecurityService
    notifications: NotificationService
    event_log: EventLog
    facade: SmartHomeFacade
    simulator: HomeSimulator
    scheduler: Scheduler
    health: DeviceHealthMonitor
    backup: BackupService
    presence: PresenceService | None = None
    auto_arm: AutoArmPolicy | None = None
    vacation: VacationService | None = None
    transitions: TransitionService | None = None
    time_travel: TimeTravelService | None = None
    audit: AuditTrail | None = None
    budget: EnergyBudgetService | None = None
    plugins: list[PluginInfo] = field(default_factory=list)
    channels: dict = field(default_factory=dict)
    database: object | None = None

    def tick(self) -> None:
        """Kalp atışı: simülasyondan bağımsız olarak her saniye çağrılır."""
        self._beats = getattr(self, "_beats", 0) + 1
        self.scheduler.tick()
        self.security.tick()
        if self.transitions is not None:
            self.transitions.tick()
        self.health.tick()
        if self.energy.meter is not None:
            self.energy.meter.update()
        if self._beats % 5 == 1:  # grafik için 5 sn'de bir örnek
            self.energy.sample()
        if self.budget is not None and self._beats % 60 == 1:  # bütçe dakikada bir
            self.budget.check()


def build_container(
    settings: SettingsData | None = None,
    clock: Callable[[], datetime] = datetime.now,
    simulator_seed: int | None = None,
) -> Container:
    settings = settings or SettingsData()
    bus = EventBus()
    factory = default_factory()
    plugins = load_plugins(factory, settings.plugins.split(","))  # depolar cihazları yüklemeden önce

    database = None
    if settings.db_path:
        from smarthome.infrastructure.persistence.sqlite import (
            SQLiteDatabase,
            SQLiteDeviceRepository,
            SQLiteEventStore,
            SQLiteKeyValueStore,
            SQLiteRoomRepository,
            SQLiteUserRepository,
        )

        database = SQLiteDatabase(settings.db_path)
        room_repo: RoomRepository = SQLiteRoomRepository(database)
        device_repo: DeviceRepository = SQLiteDeviceRepository(database, factory)
        user_repo: UserRepository = SQLiteUserRepository(database)
        store: KeyValueStore = SQLiteKeyValueStore(database)
        event_store: EventStore = SQLiteEventStore(database)
        audit_store: EventStore = SQLiteEventStore(database, retention=200_000, table="audit_log")
    else:
        room_repo, device_repo = InMemoryRoomRepository(), InMemoryDeviceRepository()
        user_repo, store = InMemoryUserRepository(), InMemoryKeyValueStore()
        event_store = InMemoryEventStore()
        audit_store = InMemoryEventStore(capacity=5000)

    devices = DeviceService(device_repo, room_repo, bus)
    rooms = RoomService(room_repo, device_repo)
    invoker = CommandInvoker()
    sun = SunService(
        settings.latitude,
        settings.longitude,
        timedelta(hours=settings.utc_offset_hours) if settings.utc_offset_hours is not None else None,
        clock=clock,
    )
    scheduler = Scheduler(bus, clock=clock, store=store, sun=sun)
    event_log = EventLog(bus, event_store)
    audit = AuditTrail(audit_store)
    scenes = SceneService(store, devices, invoker, bus)
    meter = EnergyMeter(devices, store, clock=clock)
    energy = EnergyManager(devices, invoker, bus, tariff_per_kwh=settings.tariff_per_kwh, meter=meter)
    security = SecurityService(
        SecuritySystem(
            pin=settings.security_pin,
            exit_delay_seconds=settings.exit_delay_seconds,
            entry_delay_seconds=settings.entry_delay_seconds,
            clock=clock,
        ),
        bus,
    )

    budget = EnergyBudgetService(
        meter,
        store,
        bus,
        settings.tariff_per_kwh,
        switch_to_eco=lambda: energy.apply("eco", actor="Enerji bütçesi"),
        clock=clock,
    )

    channels = {"push": push_channel(), "email": email_channel(), "sms": sms_channel()}
    inbox = InboxHandler()
    chain = build_default_chain(
        inbox, channels["push"], channels["email"], channels["sms"], QuietHoursFilter(clock=clock)
    )
    notifications = NotificationService(chain, inbox, bus)

    def on_budget_alert(event: DomainEvent) -> None:
        if not isinstance(event, EnergyBudgetAlert):
            return
        projected = f", ay sonu tahmini ₺{event.projected:.0f}" if event.projected is not None else ""
        if event.level == "exceeded":
            title, severity = "Enerji bütçesi aşıldı", "critical"
        else:
            title, severity = "Enerji bütçesi uyarısı", "warning"
        eco = " Eko moda geçildi." if event.switched_to_eco else ""
        notifications.notify(
            title, f"Bu ay ₺{event.spent:.0f} / ₺{event.budget:.0f} harcandı{projected}.{eco}", severity
        )

    bus.subscribe(EnergyBudgetAlert.TOPIC, on_budget_alert)

    def scene_actions(scene_id: str) -> list[dict] | None:
        data = store.get(SceneService.NAMESPACE, scene_id)
        return data["actions"] if data else None

    validator = RuleValidator(
        device_lookup=devices.get,
        scene_actions=scene_actions,
        energy_modes=lambda: [s["key"] for s in energy.strategies()],
    )
    rules = RuleService(store, validator)
    presence = PresenceService(store, user_repo, bus, clock=clock)
    auto_arm = AutoArmPolicy(security, bus, enabled=settings.auto_arm)

    def sunset_minute(day: str) -> int | None:
        sunset = sun.times(date.fromisoformat(day)).sunset
        return sunset.hour * 60 + sunset.minute if sunset else None

    vacation = VacationService(
        devices, store, bus, occupied=lambda: presence.occupied, clock=clock, sunset_minute=sunset_minute
    )
    health = DeviceHealthMonitor(devices, bus, clock=clock, sensor_timeout_seconds=settings.sensor_timeout_seconds)
    transitions = TransitionService(devices, store, clock=clock)
    time_travel = TimeTravelService(
        event_store,
        devices,
        security_mode=lambda: security.system.mode.value,
        energy_mode=lambda: energy.current_mode,
        presence=lambda: {r.user_id: r.home for r in presence.household.residents},
    )
    executor = ActionExecutor()
    executor.register("set", lambda a, actor: devices.set_attribute(a["device_id"], a["attribute"], a["value"]))
    executor.register("scene", lambda a, actor: scenes.activate(a["scene_id"], actor=actor))
    executor.register("energy_mode", lambda a, actor: energy.apply(a["mode"], actor=actor))
    executor.register(
        "fade",
        lambda a, actor: transitions.start(
            a["device_id"], a["to"], a["duration_seconds"], a.get("attribute", "brightness"), a.get("curve")
        ),
    )
    executor.register(
        "notify",
        lambda a, actor: notifications.notify(a.get("title", "Otomasyon"), a["message"], a.get("severity", "info")),
    )
    engine = RuleEngine(
        rules,
        executor,
        bus,
        device_state=lambda d, attr: devices.get(d).get(attr),
        security_mode=lambda: security.system.mode.value,
        clock=clock,
        scheduler=scheduler,
        context_extras=lambda: {"is_dark": sun.is_dark(), "occupied": presence.occupied},
    )
    engine.start()
    scheduler.restore()  # yeniden başlatmadan önce kurulmuş gecikmeli eylemler

    backup = BackupService(
        settings.home_name,
        device_repo,
        room_repo,
        factory,
        scenes,
        rules,
        invoker,
        scheduler,
        bus,
        energy_modes=lambda: [m["key"] for m in energy.strategies()],
        clock=clock,
    )
    facade = SmartHomeFacade(
        settings.home_name,
        devices,
        rooms,
        factory,
        invoker,
        scenes,
        rules,
        engine,
        energy,
        security,
        notifications,
        user_repo,
        event_log,
        scheduler,
        health,
        sun,
        backup,
        clock=clock,
        token_ttl_days=settings.token_ttl_days,
        presence=presence,
        vacation=vacation,
        transitions=transitions,
        time_travel=time_travel,
        audit=audit,
        budget=budget,
        plugins=lambda: [p.to_dict() for p in plugins],
        dormant_devices=lambda: getattr(device_repo, "dormant", []),
    )
    simulator = HomeSimulator(devices, bus, seed=simulator_seed, clock=clock)

    container = Container(
        settings,
        bus,
        factory,
        device_repo,
        room_repo,
        user_repo,
        store,
        devices,
        rooms,
        invoker,
        scenes,
        rules,
        engine,
        energy,
        security,
        notifications,
        event_log,
        facade,
        simulator,
        scheduler,
        health,
        backup,
        presence,
        auto_arm,
        vacation,
        transitions,
        time_travel,
        audit,
        budget,
        plugins,
        channels,
        database,
    )

    needs_seed = settings.seed and (database is None or database.is_empty())
    if needs_seed:
        from smarthome.infrastructure.seed import seed_demo_home

        seed_demo_home(container)
    presence.sync_residents()  # tohum kullanıcıları hane üyesi olur
    return container
