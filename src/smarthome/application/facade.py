"""SmartHomeFacade — Facade deseni.

Alt sistemler (cihazlar, odalar, komutlar, sahneler, kurallar, enerji,
güvenlik, bildirimler, kullanıcılar) kendi başına karmaşıktır. Facade,
sunum katmanına (REST API, CLI, testler) **tek ve sade** bir giriş noktası
sunar. API katmanı hiçbir alt sistemi doğrudan tanımaz.

Metotlardaki ``@requires`` işaretleri ``AuthorizationProxy`` tarafından
okunur; facade'ın kendisi yetki denetimi yapmaz (SRP).
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from smarthome.application.access import requires
from smarthome.application.audit import AuditTrail
from smarthome.application.automation import RuleEngine, RuleService
from smarthome.application.backup import BackupService
from smarthome.application.commands import CommandInvoker, LoggingCommand, SetAttributeCommand
from smarthome.application.devices import DeviceService, RoomService
from smarthome.application.energy import EnergyManager
from smarthome.application.energy.budget import EnergyBudgetService
from smarthome.application.event_log import EventLog
from smarthome.application.health import DeviceHealthMonitor
from smarthome.application.notifications import NotificationService
from smarthome.application.ports import DeviceFactoryPort, UserRepository
from smarthome.application.presence import PresenceService
from smarthome.application.scenes import SceneService
from smarthome.application.scheduler import Scheduler
from smarthome.application.security import SecurityService
from smarthome.application.sun import SunService
from smarthome.application.time_travel import TimeTravelService
from smarthome.application.transitions import TransitionService
from smarthome.application.vacation import VacationService
from smarthome.domain.devices.base import Device
from smarthome.domain.exceptions import AuthenticationError, InvalidValueError
from smarthome.domain.home import build_home_tree
from smarthome.domain.users import Permission, Role, User


class SmartHomeFacade:
    def __init__(
        self,
        home_name: str,
        devices: DeviceService,
        rooms: RoomService,
        factory: DeviceFactoryPort,
        invoker: CommandInvoker,
        scenes: SceneService,
        rules: RuleService,
        engine: RuleEngine,
        energy: EnergyManager,
        security: SecurityService,
        notifications: NotificationService,
        users: UserRepository,
        event_log: EventLog,
        scheduler: Scheduler,
        health: DeviceHealthMonitor,
        sun: SunService,
        backup: BackupService,
        clock: Callable[[], datetime] = datetime.now,
        token_ttl_days: int = 90,
        presence: PresenceService | None = None,
        vacation: VacationService | None = None,
        transitions: TransitionService | None = None,
        time_travel: TimeTravelService | None = None,
        audit: AuditTrail | None = None,
        budget: EnergyBudgetService | None = None,
        plugins: Callable[[], list[dict]] = list,
        dormant_devices: Callable[[], list[dict]] = list,
    ) -> None:
        self._plugins = plugins
        self._dormant_devices = dormant_devices
        self._budget = budget
        self._audit = audit
        self._time_travel = time_travel
        self._transitions = transitions
        self._vacation = vacation
        self._clock = clock
        self._presence = presence
        self.token_ttl_days = token_ttl_days
        self._backup = backup
        self._sun = sun
        self._health = health
        self._scheduler = scheduler
        self.home_name = home_name
        self._devices = devices
        self._rooms = rooms
        self._factory = factory
        self._invoker = invoker
        self._scenes = scenes
        self._rules = rules
        self._engine = engine
        self._energy = energy
        self._security = security
        self._notifications = notifications
        self._users = users
        self._event_log = event_log

    # ================================================================ kimlik
    def authenticate(self, token: str | None) -> User:
        user = self._users.by_token(token) if token else None
        if user is None:
            raise AuthenticationError("Geçersiz veya eksik erişim anahtarı")
        user.check_active(self._clock())  # süresi dolmuş / iptal edilmiş anahtar
        return user

    def _new_expiry(self) -> datetime | None:
        return self._clock() + timedelta(days=self.token_ttl_days) if self.token_ttl_days > 0 else None

    def _user(self, user_id: str) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise InvalidValueError(f"Kullanıcı bulunamadı: {user_id}")
        return user

    def rotate_own_token(self, user_id: str) -> dict:
        """Kullanıcı kendi anahtarını yeniler: eskisi anında geçersizleşir, süre baştan başlar."""
        user = self._user(user_id)
        token = user.issue_token(self._new_expiry())
        self._users.save(user)
        return {**user.to_dict(), "token": token}

    @requires(Permission.MANAGE_USERS)
    def reset_user_token(self, user_id: str) -> dict:
        """Yönetici bir kullanıcıya yeni anahtar verir (kayıp/sızmış anahtar, iptal edilmiş hesap)."""
        user = self._user(user_id)
        token = user.issue_token(self._new_expiry())
        self._users.save(user)
        return {**user.to_dict(), "token": token}

    @requires(Permission.MANAGE_USERS)
    def revoke_user(self, user_id: str, actor: str = "system") -> dict:
        """Hesabı anında devre dışı bırakır (ör. kaybolan telefon)."""
        user = self._user(user_id)
        if user.name == actor:
            raise InvalidValueError("Kendi hesabınızı iptal edemezsiniz")
        user.revoke()
        self._users.save(user)
        self._sync_presence()
        return user.to_dict()

    # ================================================================ cihazlar
    def get_device(self, device_id: str) -> Device:
        return self._devices.get(device_id)

    def list_devices(self, room_id: str | None = None, device_type: str | None = None) -> list[dict]:
        return [d.to_dict() for d in self._devices.list(room_id, device_type)]

    def device_details(self, device_id: str) -> dict:
        return self._devices.get(device_id).to_dict()

    def device_health(self) -> dict:
        """Son görülme, pil ve durum (ok / warning / offline)."""
        return {
            "summary": self._health.summary(),
            "devices": self._health.report(),
            "sensor_timeout_seconds": self._health.sensor_timeout_seconds,
        }

    def device_catalog(self) -> list[dict]:
        return self._factory.catalog()

    @requires(Permission.CONTROL_DEVICES)
    def control_device(
        self, device_id: str, attribute: str, value: Any, actor: str = "system", expected_version: int | None = None
    ) -> dict:
        """``expected_version`` verilirse iyimser kilitleme: cihaz bu arada değiştiyse 409."""
        command = LoggingCommand(SetAttributeCommand(self._devices, device_id, attribute, value, expected_version))
        self._invoker.execute(command, actor=actor)
        return self._devices.get(device_id).to_dict()

    @requires(Permission.MANAGE_DEVICES)
    def add_device(self, device_type: str, name: str, room_id: str | None = None, vendor: str = "generic") -> dict:
        if not name.strip():
            raise InvalidValueError("Cihaz adı boş olamaz")
        device = self._factory.create(device_type, name.strip(), room_id, vendor)
        return self._devices.register(device).to_dict()

    @requires(Permission.MANAGE_DEVICES)
    def update_device(self, device_id: str, name: str | None = None, room_id: str | None = None) -> dict:
        return self._devices.rename(device_id, name or "", room_id).to_dict()

    @requires(Permission.MANAGE_DEVICES)
    def remove_device(self, device_id: str) -> None:
        self._devices.remove(device_id)

    @requires(Permission.MANAGE_DEVICES)
    def set_device_online(self, device_id: str, online: bool) -> dict:
        """Bağlantı kopması/geri gelmesi senaryosunu simüle eder."""
        self._devices.set_online(device_id, online)
        return self._devices.get(device_id).to_dict()

    @requires(Permission.MANAGE_DEVICES)
    def simulate_sensor(self, device_id: str, attribute: str, value: Any) -> dict:
        """Demo/test amaçlı elle sensör okuması üretir (ör. duman algılandı)."""
        self._devices.report(device_id, attribute, value)
        return self._devices.get(device_id).to_dict()

    # ============================================================ geçmiş/undo
    @requires(Permission.CONTROL_DEVICES)
    def undo(self, actor: str = "system") -> dict:
        return self._invoker.undo(actor).to_dict()

    @requires(Permission.CONTROL_DEVICES)
    def redo(self, actor: str = "system") -> dict:
        return self._invoker.redo(actor).to_dict()

    def command_history(self, limit: int = 50, actor: str = "system") -> dict:
        """Ortak denetim kaydı + çağıran kullanıcının kendi undo/redo durumu."""
        return {
            "can_undo": self._invoker.can_undo(actor),
            "can_redo": self._invoker.can_redo(actor),
            "items": self._invoker.history(limit),
        }

    def recent_events(
        self,
        limit: int = 50,
        topic_prefix: str | None = None,
        device_id: str | None = None,
        since: datetime | None = None,
    ) -> list[dict]:
        return self._event_log.recent(min(max(limit, 1), 1000), topic_prefix, device_id, since)

    def event_stats(self, since: datetime | None = None) -> dict:
        return {"total": len(self._event_log), "by_topic": self._event_log.stats(since)}

    # ================================================================== odalar
    def list_rooms(self) -> list[dict]:
        result = []
        for room in self._rooms.list():
            devices = self._devices.list(room_id=room.id)
            result.append(
                {
                    **room.to_dict(),
                    "device_count": len(devices),
                    "power_watts": round(sum(d.power_consumption_watts() for d in devices), 2),
                }
            )
        return result

    @requires(Permission.MANAGE_DEVICES)
    def create_room(self, name: str, floor: str = "Zemin Kat", icon: str = "🏠") -> dict:
        if not name.strip():
            raise InvalidValueError("Oda adı boş olamaz")
        return self._rooms.create(name.strip(), floor, icon).to_dict()

    @requires(Permission.MANAGE_DEVICES)
    def delete_room(self, room_id: str) -> None:
        self._rooms.delete(room_id)

    def home_tree(self) -> dict:
        return build_home_tree(self.home_name, self._rooms.list(), self._devices.list()).to_tree()

    # ================================================================ sahneler
    def list_scenes(self) -> list[dict]:
        return [s.to_dict() for s in self._scenes.list()]

    @requires(Permission.MANAGE_AUTOMATIONS)
    def create_scene(self, name: str, actions: list[dict], icon: str = "✨") -> dict:
        builder = self._scenes.builder(name).icon(icon)
        for a in actions:
            builder.set(a["device_id"], a["attribute"], a["value"])
        return self._scenes.save(builder.build()).to_dict()

    @requires(Permission.MANAGE_AUTOMATIONS)
    def capture_scene(self, name: str, device_ids: list[str], icon: str = "📸") -> dict:
        """Seçili cihazların ŞU ANKİ durumundan sahne oluşturur (Memento benzeri anlık görüntü)."""
        builder = self._scenes.builder(name).icon(icon)
        for device_id in device_ids:
            device = self._devices.get(device_id)
            for attr, spec in device.ATTRIBUTES.items():
                if spec.writable:
                    builder.set(device_id, attr, device.get(attr))
        return self._scenes.save(builder.build()).to_dict()

    @requires(Permission.CONTROL_DEVICES)
    def activate_scene(self, scene_id: str, actor: str = "system") -> dict:
        macro = self._scenes.activate(scene_id, actor=actor)
        return {"scene_id": scene_id, "failures": [{"action": a, "error": e} for a, e in macro.failures]}

    @requires(Permission.MANAGE_AUTOMATIONS)
    def duplicate_scene(self, scene_id: str, new_name: str) -> dict:
        return self._scenes.duplicate(scene_id, new_name).to_dict()

    @requires(Permission.MANAGE_AUTOMATIONS)
    def delete_scene(self, scene_id: str) -> None:
        self._scenes.delete(scene_id)

    # ================================================================ kurallar
    def list_rules(self) -> list[dict]:
        return [r.to_dict() for r in self._rules.list()]

    @requires(Permission.MANAGE_AUTOMATIONS)
    def create_rule(self, data: dict) -> dict:
        return self._rules.create(data).to_dict()

    @requires(Permission.MANAGE_AUTOMATIONS)
    def update_rule(self, rule_id: str, data: dict) -> dict:
        return self._rules.update(rule_id, data).to_dict()

    @requires(Permission.MANAGE_AUTOMATIONS)
    def set_rule_enabled(self, rule_id: str, enabled: bool) -> dict:
        return self._rules.set_enabled(rule_id, enabled).to_dict()

    @requires(Permission.MANAGE_AUTOMATIONS)
    def delete_rule(self, rule_id: str) -> None:
        self._rules.delete(rule_id)
        self._scheduler.cancel_prefix(f"rule:{rule_id}:")

    def sun_status(self) -> dict:
        """Bugünün gün doğumu/batımı ve hava karanlık mı."""
        return self._sun.status()

    def list_timers(self) -> list[dict]:
        return self._scheduler.pending()

    @requires(Permission.MANAGE_AUTOMATIONS)
    def cancel_timer(self, key: str) -> dict:
        return {"cancelled": self._scheduler.cancel(key)}

    @requires(Permission.MANAGE_AUTOMATIONS)
    def run_rule(self, rule_id: str) -> dict:
        return self._engine.run_now(rule_id)

    def rule_analysis(self) -> dict:
        """Kurallar arası bağımlılık grafiği ve (varsa) döngü."""
        return self._rules.analysis()

    def rule_log(self, limit: int = 50) -> list[dict]:
        return list(reversed(self._engine.log[-limit:]))

    # ================================================================== enerji
    def energy_report(self) -> dict:
        return self._energy.report()

    def energy_history(self) -> list[dict]:
        return self._energy.history()

    def energy_modes(self) -> list[dict]:
        return self._energy.strategies()

    @requires(Permission.CONTROL_DEVICES)
    def set_energy_mode(self, mode: str, actor: str = "system") -> dict:
        macro = self._energy.apply(mode, actor=actor)
        return {"mode": mode, "changes": len(macro.commands), "failures": len(macro.failures)}

    # ================================================================ güvenlik
    def security_status(self) -> dict:
        return self._security.status()

    @requires(Permission.MANAGE_SECURITY)
    def arm_security(self, mode: str, pin: str) -> dict:
        return self._security.arm(mode, pin)

    @requires(Permission.MANAGE_SECURITY)
    def disarm_security(self, pin: str) -> dict:
        return self._security.disarm(pin)

    @requires(Permission.MANAGE_USERS)
    def reset_security_lockout(self) -> dict:
        return self._security.reset_lockout()

    @requires(Permission.MANAGE_USERS)
    def change_security_pin(self, old_pin: str, new_pin: str) -> None:
        self._security.change_pin(old_pin, new_pin)

    # ============================================================= bildirimler
    def notifications(self, limit: int = 50, unread_only: bool = False) -> dict:
        return {
            "unread": self._notifications.unread_count(),
            "items": self._notifications.inbox(limit, unread_only),
            "chain": self._notifications.chain_description(),
        }

    def mark_notifications_read(self) -> dict:
        return {"marked": self._notifications.mark_all_read()}

    @requires(Permission.MANAGE_AUTOMATIONS)
    def send_notification(self, title: str, message: str, severity: str = "info") -> dict:
        return self._notifications.notify(title, message, severity).to_dict()

    # =============================================================== kullanıcı
    @requires(Permission.MANAGE_USERS)
    def list_users(self) -> list[dict]:
        return [u.to_dict() for u in self._users.list()]

    @requires(Permission.MANAGE_USERS)
    def create_user(self, name: str, role: str) -> dict:
        try:
            role_enum = Role(role)
        except ValueError:
            raise InvalidValueError(f"Geçersiz rol: {role}") from None
        if not name.strip():
            raise InvalidValueError("Kullanıcı adı boş olamaz")
        user, token = User.create(secrets.token_hex(4), name.strip(), role_enum, expires_at=self._new_expiry())
        self._users.save(user)
        self._sync_presence()
        return {**user.to_dict(), "token": token}  # düz metin anahtar YALNIZCA bir kez gösterilir

    @requires(Permission.MANAGE_USERS)
    def delete_user(self, user_id: str) -> None:
        if not self._users.delete(user_id):
            raise InvalidValueError(f"Kullanıcı bulunamadı: {user_id}")
        self._sync_presence()

    # ================================================================= varlık
    def _presence_service(self) -> PresenceService:
        if self._presence is None:
            raise InvalidValueError("Varlık takibi etkin değil")
        return self._presence

    def _sync_presence(self) -> None:
        if self._presence is not None:
            self._presence.sync_residents()

    def presence_status(self) -> dict:
        return self._presence_service().status()

    def set_my_presence(self, user_id: str, home: bool, source: str = "manual") -> dict:
        """Kullanıcı kendi konumunu bildirir (telefon geofence'i, Wi-Fi...)."""
        return self._presence_service().set(user_id, home, source)

    @requires(Permission.MANAGE_USERS)
    def set_presence(self, user_id: str, home: bool, source: str = "manual") -> dict:
        """Yönetici başka bir hane üyesinin durumunu düzeltir."""
        return self._presence_service().set(user_id, home, source)

    # ============================================================== eklentiler
    def list_plugins(self) -> dict:
        """Yüklenen eklentiler, sağladıkları türler ve türü bilinmeyen (uykudaki) cihazlar."""
        return {"plugins": self._plugins(), "dormant_devices": self._dormant_devices()}

    # ========================================================= enerji bütçesi
    def _budget_service(self) -> EnergyBudgetService:
        if self._budget is None:
            raise InvalidValueError("Enerji bütçesi etkin değil")
        return self._budget

    def energy_budget(self) -> dict:
        return self._budget_service().status()

    @requires(Permission.MANAGE_AUTOMATIONS)
    def configure_energy_budget(
        self, monthly_budget: float | None, warn_at_percent: float | None = None, auto_eco: bool | None = None
    ) -> dict:
        return self._budget_service().configure(monthly_budget, warn_at_percent, auto_eco)

    # ========================================================= denetim kaydı
    def _audit_trail(self) -> AuditTrail:
        if self._audit is None:
            raise InvalidValueError("Denetim kaydı etkin değil")
        return self._audit

    @requires(Permission.MANAGE_USERS)
    def audit_log(
        self,
        actor_name: str | None = None,
        action: str | None = None,
        outcome: str | None = None,
        target: str | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[dict]:
        return self._audit_trail().query(actor_name, action, outcome, target, since, limit)

    @requires(Permission.MANAGE_USERS)
    def audit_summary(self, since: datetime | None = None) -> dict:
        return self._audit_trail().summary(since)

    @requires(Permission.MANAGE_USERS)
    def audit_csv(self, since: datetime | None = None, limit: int = 5000) -> str:
        trail = self._audit_trail()
        return trail.to_csv(trail.query(since=since, limit=limit))

    # ===================================================== zamanda yolculuk
    def state_at(self, at: datetime) -> dict:
        """Evin geçmişteki bir andaki durumu (olaylar ters oynatılarak kurulur)."""
        if self._time_travel is None:
            raise InvalidValueError("Zamanda yolculuk etkin değil")
        return self._time_travel.state_at(at)

    # ======================================================= yumuşak geçiş
    def _transition_service(self) -> TransitionService:
        if self._transitions is None:
            raise InvalidValueError("Yumuşak geçiş etkin değil")
        return self._transitions

    @requires(Permission.CONTROL_DEVICES)
    def fade_device(
        self,
        device_id: str,
        target: float,
        duration_seconds: int,
        attribute: str = "brightness",
        curve: str | None = None,
    ) -> dict:
        return self._transition_service().start(device_id, target, duration_seconds, attribute, curve)

    def list_transitions(self) -> list[dict]:
        return self._transition_service().list()

    @requires(Permission.CONTROL_DEVICES)
    def cancel_transition(self, device_id: str, attribute: str = "brightness") -> bool:
        return self._transition_service().cancel(device_id, attribute)

    # ============================================================ tatil modu
    def _vacation_service(self) -> VacationService:
        if self._vacation is None:
            raise InvalidValueError("Tatil modu etkin değil")
        return self._vacation

    def vacation_status(self) -> dict:
        return {**self._vacation_service().status(), "plan": self._vacation_service().plan()}

    @requires(Permission.MANAGE_SECURITY)
    def configure_vacation(
        self,
        enabled: bool,
        end: str | None = None,
        lights: list[str] | None = None,
        only_when_away: bool | None = None,
    ) -> dict:
        self._vacation_service().configure(enabled, end=end, lights=lights, only_when_away=only_when_away)
        return self.vacation_status()

    # ============================================================== yedekleme
    @requires(Permission.MANAGE_USERS)
    def export_backup(self) -> dict:
        """Odalar, cihazlar, sahneler, kurallar (kullanıcılar ve anahtarlar hariç)."""
        return self._backup.export()

    @requires(Permission.MANAGE_USERS)
    def restore_backup(self, data: dict, dry_run: bool = False) -> dict:
        """Önce tamamını doğrular; hata varsa hiçbir şey değişmez."""
        return self._backup.restore(data, dry_run=dry_run)

    # ================================================================== özet
    def dashboard(self) -> dict:
        devices = self._devices.list()
        report = self._energy.report()
        return {
            "home_name": self.home_name,
            "device_count": len(devices),
            "online_count": sum(1 for d in devices if d.online),
            "lights_on": sum(1 for d in devices if d.type.value == "light" and d.get("power")),
            "room_count": len(self._rooms.list()),
            "security": self._security.status(),
            "energy_mode": self._energy.current_mode,
            "total_watts": report["total_watts"],
            "estimated_daily_cost": report["estimated_daily_cost"],
            "unread_notifications": self._notifications.unread_count(),
            "health": self._health.summary(),
            "sun": self._sun.status(),
            "active_rules": sum(1 for r in self._rules.list() if r.enabled),
            "scene_count": len(self._scenes.list()),
            "presence": self._presence.status() if self._presence else None,
            "vacation": self._vacation.enabled if self._vacation else False,
            "budget": (self._budget.status()["current"] if self._budget else None),
        }
