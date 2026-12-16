"""Demo ev verisi: odalar, cihazlar, kullanıcılar, sahneler ve kurallar."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from smarthome.application.scenes.scene import default_scenes
from smarthome.domain.devices import TemperatureSensor, Thermostat
from smarthome.domain.home import Room
from smarthome.domain.users import Role, User

if TYPE_CHECKING:  # pragma: no cover
    from smarthome.infrastructure.container import Container

ROOMS = [
    ("salon", "Salon", "Zemin Kat", "🛋️"),
    ("mutfak", "Mutfak", "Zemin Kat", "🍳"),
    ("giris", "Giriş", "Zemin Kat", "🚪"),
    ("yatak-odasi", "Yatak Odası", "1. Kat", "🛏️"),
    ("cocuk-odasi", "Çocuk Odası", "1. Kat", "🧸"),
    ("banyo", "Banyo", "1. Kat", "🛁"),
    ("bahce", "Bahçe", "Dış Alan", "🌳"),
]

# (id, tip, ad, oda, satıcı)
DEVICES = [
    ("light-salon", "light", "Salon Avize", "salon", "lumi"),
    ("light-salon-lambader", "light", "Lambader", "salon", "generic"),
    ("thermo-salon", "thermostat", "Salon Termostatı", "salon", "thermoco"),
    ("temp-salon", "temperature_sensor", "Salon Sıcaklık", "salon", "generic"),
    ("motion-salon", "motion_sensor", "Salon Hareket", "salon", "generic"),
    ("plug-tv", "smart_plug", "TV Prizi", "salon", "generic"),
    ("blinds-salon", "blinds", "Salon Panjur", "salon", "generic"),
    ("light-mutfak", "light", "Mutfak Tavan", "mutfak", "generic"),
    ("smoke-mutfak", "smoke_detector", "Mutfak Duman Dedektörü", "mutfak", "generic"),
    ("plug-kettle", "smart_plug", "Kettle Prizi", "mutfak", "generic"),
    ("lock-front", "door_lock", "Ön Kapı Kilidi", "giris", "generic"),
    ("contact-front", "contact_sensor", "Ön Kapı Sensörü", "giris", "generic"),
    ("light-giris", "light", "Giriş Işığı", "giris", "generic"),
    ("motion-giris", "motion_sensor", "Giriş Hareket", "giris", "generic"),
    ("light-yatak", "light", "Yatak Odası Işığı", "yatak-odasi", "lumi"),
    ("thermo-yatak", "thermostat", "Yatak Odası Termostatı", "yatak-odasi", "generic"),
    ("temp-yatak", "temperature_sensor", "Yatak Odası Sıcaklık", "yatak-odasi", "generic"),
    ("blinds-yatak", "blinds", "Yatak Odası Perde", "yatak-odasi", "generic"),
    ("contact-pencere-yatak", "contact_sensor", "Yatak Odası Pencere", "yatak-odasi", "generic"),
    ("light-cocuk", "light", "Çocuk Odası Gece Lambası", "cocuk-odasi", "generic"),
    ("light-banyo", "light", "Banyo Işığı", "banyo", "generic"),
    ("camera-bahce", "camera", "Bahçe Kamerası", "bahce", "generic"),
    ("light-bahce", "light", "Bahçe Aydınlatma", "bahce", "generic"),
    ("motion-bahce", "motion_sensor", "Bahçe Hareket", "bahce", "generic"),
]

RULES: list[dict[str, Any]] = [
    {
        "id": "night-entry-light",
        "name": "Gece giriş ışığı",
        "description": "Hava karanlıkken girişte hareket olunca ışığı kısık aç; 2 dk hareket olmazsa kapat.",
        "trigger": {"event": "sensor.reported", "device_id": "motion-giris", "attribute": "motion", "value": True},
        "condition": {"all": [{"sun": "dark"}, {"not": {"security_mode": "armed_away"}}]},
        "actions": [
            {"type": "set", "device_id": "light-giris", "attribute": "brightness", "value": 25},
            {"type": "set", "device_id": "light-giris", "attribute": "power", "value": True},
            {"type": "set", "device_id": "light-giris", "attribute": "power", "value": False, "delay_seconds": 120},
        ],
        "cooldown_seconds": 0,
    },
    {
        "id": "high-temp-warning",
        "name": "Salon çok sıcak uyarısı",
        "trigger": {"event": "sensor.reported", "device_id": "temp-salon", "attribute": "temperature", "above": 27},
        "actions": [{"type": "notify", "title": "🌡️ Sıcaklık", "message": "Salon 27°C'yi aştı", "severity": "warning"}],
        "cooldown_seconds": 900,
    },
    {
        "id": "alarm-panic",
        "name": "Alarm → Panik sahnesi",
        "description": "Alarm çalınca tüm ışıkları aç ve bahçe kamerasını kayda al.",
        "trigger": {"event": "security.alarm_triggered"},
        "actions": [{"type": "scene", "scene_id": "panic"}],
    },
    {
        "id": "smoke-unlock",
        "name": "Dumanda kapıyı aç",
        "description": "Yangın riskinde tahliye için ön kapı kilidini aç.",
        "trigger": {"event": "sensor.reported", "device_id": "smoke-mutfak", "attribute": "smoke", "value": True},
        "actions": [
            {"type": "set", "device_id": "lock-front", "attribute": "locked", "value": False},
            {"type": "notify", "title": "🔥 Yangın", "message": "Tahliye için ön kapı açıldı", "severity": "critical"},
        ],
    },
    {
        "id": "sunset-routine",
        "name": "Gün batımı rutini",
        "description": "Gün batımında salon panjurunu kapat, bahçe aydınlatmasını aç (tarihe göre otomatik kayar).",
        "trigger": {"sun": "sunset", "offset_minutes": 0},
        "actions": [
            {"type": "set", "device_id": "blinds-salon", "attribute": "position", "value": 0},
            {"type": "set", "device_id": "light-bahce", "attribute": "power", "value": True},
        ],
    },
    {
        "id": "sunrise-garden-off",
        "name": "Gün doğumunda bahçe ışığını kapat",
        "trigger": {"sun": "sunrise", "offset_minutes": 15},
        "actions": [{"type": "set", "device_id": "light-bahce", "attribute": "power", "value": False}],
    },
    {
        "id": "wake-up-light",
        "name": "Uyandırma ışığı (gün doğumu simülasyonu)",
        "trigger": {"time": "06:45", "weekdays": [0, 1, 2, 3, 4]},
        "actions": [
            {"type": "fade", "device_id": "light-yatak", "to": 100, "duration_seconds": 900, "curve": "perceptual"}
        ],
    },
    {
        "id": "weekday-morning",
        "name": "Hafta içi sabah rutini",
        "trigger": {"time": "07:00", "weekdays": [0, 1, 2, 3, 4]},
        "actions": [{"type": "scene", "scene_id": "good-morning"}],
    },
    {
        "id": "garden-night-recording",
        "name": "Bahçede gece hareketi → kayıt",
        "trigger": {"event": "sensor.reported", "device_id": "motion-bahce", "attribute": "motion", "value": True},
        "condition": {"time_between": ["20:00", "07:00"]},
        "actions": [
            {"type": "set", "device_id": "camera-bahce", "attribute": "recording", "value": True},
            {"type": "set", "device_id": "light-bahce", "attribute": "power", "value": True},
        ],
        "cooldown_seconds": 120,
    },
]


def seed_demo_home(c: Container) -> None:
    for room_id, name, floor, icon in ROOMS:
        c.room_repo.save(Room(room_id, name, floor, icon))
    for device_id, dtype, name, room, vendor in DEVICES:
        c.devices.register(c.factory.create(dtype, name, room, vendor, device_id=device_id))

    # Başlangıç durumları (gerçekçi bir akşam)
    c.devices.set_attribute("light-salon", "power", True)
    c.devices.set_attribute("light-salon", "brightness", 70)
    c.devices.set_attribute("light-salon", "color", "#FFD8A8")
    c.devices.set_attribute("plug-tv", "power", True)
    c.devices.set_attribute("blinds-salon", "position", 40)
    cast(TemperatureSensor, c.devices.get("temp-salon")).report("temperature", 21.5)
    cast(TemperatureSensor, c.devices.get("temp-yatak")).report("temperature", 19.0)
    for t in ("thermo-salon", "thermo-yatak"):
        cast(Thermostat, c.devices.get(t)).update_current_temperature(20.0)
    c.devices.set_attribute("thermo-yatak", "target_temperature", 20.0)
    for d in c.devices.list():
        d.pull_events()
        c.device_repo.save(d)

    for user_id, name, role, token in (
        ("u-admin", "Ferhat", Role.ADMIN, c.settings.admin_token),
        ("u-member", "Aile Üyesi", Role.MEMBER, "member-token"),
        ("u-guest", "Misafir", Role.GUEST, "guest-token"),
    ):
        c.user_repo.save(User.create(user_id, name, role, token)[0])

    default_scenes(c.scenes)
    panic = (
        c.scenes.builder("Panik")
        .with_id("panic")
        .icon("🚨")
        .turn_on_all_lights()
        .dim_lights_in_room(None, 100)
        .set("camera-bahce", "recording", True)
        .build()
    )
    c.scenes.save(panic)

    for rule in RULES:
        c.rules.create(rule)
