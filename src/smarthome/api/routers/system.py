"""Panel, enerji, güvenlik, bildirim, geçmiş ve kullanıcı uç noktaları."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Response
from fastapi.responses import JSONResponse

from smarthome import __version__
from smarthome.api import schemas as s
from smarthome.api.dependencies import get_container, get_home
from smarthome.application.access import AuthorizationProxy
from smarthome.infrastructure.container import Container

Home = Annotated[AuthorizationProxy, Depends(get_home)]
router = APIRouter(prefix="/api")


@router.get("/health", tags=["Sistem"], summary="Sağlık kontrolü (kimlik gerektirmez)")
async def health(container: Container = Depends(get_container)):
    return {
        "status": "ok",
        "version": __version__,
        "devices": len(container.device_repo.list()),
        "simulation": container.settings.simulation,
        "persistence": "sqlite" if container.database else "memory",
    }


@router.get("/me", tags=["Sistem"])
async def me(home: Home):
    return home.user.to_dict()


@router.get("/dashboard", tags=["Sistem"], summary="Özet panel verisi")
async def dashboard(home: Home):
    return home.dashboard()


# -------------------------------------------------------------------- enerji
@router.get("/energy/report", tags=["Enerji"])
async def energy_report(home: Home):
    return home.energy_report()


@router.get("/energy/history", tags=["Enerji"])
async def energy_history(home: Home):
    return home.energy_history()


@router.get("/energy/modes", tags=["Enerji"], summary="Enerji stratejileri (Strategy)")
async def energy_modes(home: Home):
    return home.energy_modes()


@router.get("/energy/budget", tags=["Enerji"], summary="Aylık bütçe, harcanan ve ay sonu tahmini")
async def energy_budget(home: Home):
    return home.energy_budget()


@router.put("/energy/budget", tags=["Enerji"], summary="Aylık enerji bütçesini ayarla")
async def configure_energy_budget(body: s.BudgetRequest, home: Home):
    return home.configure_energy_budget(body.monthly_budget, body.warn_at_percent, body.auto_eco)


@router.post("/energy/mode", tags=["Enerji"])
async def set_energy_mode(body: s.EnergyModeRequest, home: Home):
    return home.set_energy_mode(body.mode)


# ------------------------------------------------------------------ güvenlik
@router.get("/security", tags=["Güvenlik"], summary="Alarm durumu (State)")
async def security_status(home: Home):
    return home.security_status()


@router.post("/security/arm", tags=["Güvenlik"])
async def arm(body: s.ArmRequest, home: Home):
    return home.arm_security(body.mode, body.pin)


@router.post("/security/disarm", tags=["Güvenlik"])
async def disarm(body: s.PinRequest, home: Home):
    return home.disarm_security(body.pin)


@router.post("/security/reset-lockout", tags=["Güvenlik"])
async def reset_lockout(home: Home):
    return home.reset_security_lockout()


# ------------------------------------------------------------- denetim kaydı
@router.get("/audit", tags=["Geçmiş"], summary="Denetim kaydı: kim, neyi, hangi sonuçla yaptı (yönetici)")
async def audit_log(
    home: Home,
    actor: str | None = None,
    action: str | None = None,
    outcome: str | None = None,
    target: str | None = None,
    since: s.IsoDateTime | None = None,
    limit: int = 100,
):
    return home.audit_log(actor, action, outcome, target, since, limit)


@router.get("/audit/summary", tags=["Geçmiş"], summary="Denetim özeti: sonuç ve kullanıcı bazında sayılar")
async def audit_summary(home: Home, since: s.IsoDateTime | None = None):
    return home.audit_summary(since)


@router.get("/audit.csv", tags=["Geçmiş"], summary="Denetim kaydını CSV olarak indir")
async def audit_csv(home: Home, since: s.IsoDateTime | None = None):
    return Response(
        home.audit_csv(since),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="denetim-kaydi.csv"'},
    )


# ---------------------------------------------------------- zamanda yolculuk
@router.get("/time-travel", tags=["Geçmiş"], summary="Evin geçmiş bir andaki durumu (ör. dün 23:00)")
async def time_travel(at: s.IsoDateTime, home: Home):
    """Olay deposundaki değişiklikler sondan başa geri sarılarak hesaplanır.

    ``at`` saat dilimi içermiyorsa sunucunun yerel saati kabul edilir.
    """
    return home.state_at(at)


# -------------------------------------------------------------------- varlık
@router.get("/presence", tags=["Varlık"], summary="Evde kim var? (hane üyeleri)")
async def presence_status(home: Home):
    return home.presence_status()


@router.post("/presence/me", tags=["Varlık"], summary="Kendi konumunu bildir (geofence/Wi-Fi/elle)")
async def presence_me(body: s.PresenceRequest, home: Home):
    return home.set_my_presence(home.user.id, body.home, body.source)


@router.post("/presence/{user_id}", tags=["Varlık"], summary="Bir hane üyesinin durumunu düzelt (yönetici)")
async def presence_set(user_id: str, body: s.PresenceRequest, home: Home):
    return home.set_presence(user_id, body.home, body.source)


# ---------------------------------------------------------------- tatil modu
@router.get("/vacation", tags=["Varlık"], summary="Tatil modu ve bu akşamın ışık planı")
async def vacation_status(home: Home):
    return home.vacation_status()


@router.put("/vacation", tags=["Varlık"], summary="Tatil modunu aç/kapat (varlık simülasyonu)")
async def vacation_configure(body: s.VacationRequest, home: Home):
    return home.configure_vacation(body.enabled, end=body.end, lights=body.lights, only_when_away=body.only_when_away)


@router.post("/security/pin", tags=["Güvenlik"], status_code=204)
async def change_pin(body: s.ChangePinRequest, home: Home):
    home.change_security_pin(body.old_pin, body.new_pin)
    return Response(status_code=204)


# --------------------------------------------------------------- bildirimler
@router.get("/notifications", tags=["Bildirimler"])
async def notifications(home: Home, limit: int = 50, unread_only: bool = False):
    return home.notifications(limit, unread_only)


@router.post("/notifications/read", tags=["Bildirimler"])
async def mark_read(home: Home):
    return home.mark_notifications_read()


@router.post(
    "/notifications", tags=["Bildirimler"], status_code=201, summary="Bildirim gönder (Chain of Responsibility)"
)
async def send_notification(body: s.NotificationRequest, home: Home):
    return home.send_notification(body.title, body.message, body.severity)


# ------------------------------------------------------------ geçmiş / olay
@router.get("/history", tags=["Geçmiş"], summary="Komut geçmişi (audit)")
async def history(home: Home, limit: int = 50):
    return home.command_history(limit)


@router.post("/history/undo", tags=["Geçmiş"])
async def undo(home: Home):
    return home.undo()


@router.post("/history/redo", tags=["Geçmiş"])
async def redo(home: Home):
    return home.redo()


@router.get("/events", tags=["Geçmiş"], summary="Domain olayları (kalıcı, filtrelenebilir)")
async def events(
    home: Home,
    limit: int = 50,
    topic: str | None = None,
    device_id: str | None = None,
    since: s.IsoDateTime | None = None,
):
    return home.recent_events(limit, topic, device_id, since)


@router.get("/events/stats", tags=["Geçmiş"], summary="Olay sayıları (konu bazında)")
async def event_stats(home: Home, since: s.IsoDateTime | None = None):
    return home.event_stats(since)


# --------------------------------------------------------------- kullanıcılar
@router.get("/users", tags=["Kullanıcılar"])
async def list_users(home: Home):
    return home.list_users()


@router.post("/users", tags=["Kullanıcılar"], status_code=201)
async def create_user(body: s.CreateUserRequest, home: Home):
    return home.create_user(body.name, body.role)


@router.post("/me/token", tags=["Kullanıcılar"], summary="Kendi erişim anahtarını yenile (eskisi geçersizleşir)")
async def rotate_my_token(home: Home):
    return home.rotate_own_token(home.user.id)


@router.post("/users/{user_id}/token", tags=["Kullanıcılar"], summary="Kullanıcıya yeni anahtar ver (yönetici)")
async def reset_user_token(user_id: str, home: Home):
    return home.reset_user_token(user_id)


@router.post("/users/{user_id}/revoke", tags=["Kullanıcılar"], summary="Hesabı anında iptal et (yönetici)")
async def revoke_user(user_id: str, home: Home):
    return home.revoke_user(user_id)


@router.delete("/users/{user_id}", tags=["Kullanıcılar"], status_code=204)
async def delete_user(user_id: str, home: Home):
    home.delete_user(user_id)
    return Response(status_code=204)


# ---------------------------------------------------------------- yedekleme
@router.get("/backup", tags=["Yedekleme"], summary="Ev yapılandırmasını JSON olarak indir (yönetici)")
async def download_backup(home: Home):
    data = home.export_backup()
    stamp = data["created_at"][:10].replace("-", "")
    return JSONResponse(data, headers={"Content-Disposition": f'attachment; filename="smarthome-yedek-{stamp}.json"'})


@router.post("/backup/restore", tags=["Yedekleme"], summary="Yedekten geri yükle (ya hep ya hiç)")
async def restore_backup(home: Home, body: dict[str, Any] = Body(...), dry_run: bool = False):
    return home.restore_backup(body, dry_run=dry_run)
