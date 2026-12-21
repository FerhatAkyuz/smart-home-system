"""UML Bileşen diyagramı — sağlanan / gereken arayüzler (top-soket)."""

import pathlib

from umlkit import AMBER_FILL, INK, SOFT, TEAL_FILL, Canvas

OUT = pathlib.Path(__file__).resolve().parents[1]
c = Canvas(1540, 1120)


def component(x, y, w, h, name, rows=(), stereo="«component»", fill=TEAL_FILL):
    c.rect(x, y, w, h, fill=fill, rx=4)
    ix, iy = x + w - 34, y + 12  # bileşen simgesi
    c.rect(ix, iy, 20, 24, fill="#fff", stroke=INK, sw=1.5)
    c.rect(ix - 6, iy + 4, 12, 6, fill="#fff", stroke=INK, sw=1.5)
    c.rect(ix - 6, iy + 14, 12, 6, fill="#fff", stroke=INK, sw=1.5)
    c.text(x + w / 2, y + 26, stereo, 14, fill=SOFT)
    c.text(x + w / 2, y + 48, name, 17, 700)
    for i, r in enumerate(rows):
        c.text(x + w / 2, y + 74 + i * 21, r, 14, fill=SOFT)


def assembly(x, y1, y2, label, lx=None):
    """y1: gereken taraf (üst), y2: sağlayan taraf (alt)."""
    ym = (y1 + y2) / 2
    c.line(x, y1, x, ym - 15, INK, 2)
    c.path(f"M{x - 15} {ym} A15 15 0 0 1 {x + 15} {ym}", stroke=INK, sw=2)
    c.out.append(f'<circle cx="{x}" cy="{ym}" r="9" fill="#fff" stroke="{INK}" stroke-width="2"/>')
    c.line(x, ym + 9, x, y2, INK, 2)
    rows = label.split("\n")
    for i, r in enumerate(rows):
        c.text(
            (lx if lx is not None else x + 26), ym - (len(rows) - 1) * 9 + 5 + i * 19, r, 15, anchor="start", halo=True
        )


# katmanlar
component(600, 40, 340, 100, "Web Paneli", ["SPA · vanilla JS"])
assembly(770, 140, 210, "HTTP REST + WebSocket")
component(600, 210, 340, 110, "REST API", ["FastAPI · 75 işlem · /ws"])
assembly(770, 320, 390, "«interface» Facade işlemleri")
component(600, 390, 340, 100, "Erişim Denetimi", ["AuthorizationProxy · AuditTrail"])
assembly(770, 490, 560, "SmartHomeFacade")
component(
    330,
    560,
    880,
    170,
    "Uygulama Çekirdeği",
    [
        "SmartHomeFacade · DeviceService · CommandInvoker · SceneService",
        "RuleEngine · EnergyManager · SecurityService · NotificationService",
        "EventBus · Scheduler · Presence · Vacation · TimeTravel",
    ],
    fill="#EAF3F1",
)

component(
    30,
    580,
    230,
    130,
    "Domain Modeli",
    ["Device · Zone · Room", "SecuritySystem · User", "DomainEvent"],
    fill=AMBER_FILL,
)
c.arrow([(330, 645), (262, 645)], "dep", "«use»", 296, 637, 14)

component(1270, 580, 240, 110, "Simülatör", ["asyncio görevi", "sensör / enerji verisi"])
c.arrow([(1270, 635), (1212, 635)], "dep", "«use»", 1241, 627, 14)
component(1270, 390, 240, 110, "Bileşim Kökü", ["container.py", "(DI)"])
c.arrow([(1390, 500), (1390, 540), (1150, 540), (1150, 558)], "dep", "«create»", 1270, 532, 14)

# portlar (application/ports.py) — altyapı sağlar
assembly(500, 730, 900, "Repository<T>\nKeyValueStore\nEventStore", 520)
assembly(800, 730, 900, "NotificationChannel", 820)
assembly(1080, 730, 900, "DeviceFactoryPort", 1100)

component(360, 900, 290, 130, "Kalıcılık", ["SQLite · WAL · Identity Map", "bellek içi (test)"])
component(690, 900, 240, 130, "Bildirim Kanalları", ["push · e-posta · SMS"])
component(970, 900, 260, 130, "Cihaz Fabrikası", ["Factory · Prototype", "plugin giriş noktaları"])
component(1280, 900, 230, 130, "Satıcı Adaptörleri", ["Lumi · ThermoCo", "(Adapter)"])
c.arrow([(1230, 965), (1278, 965)], "dep", "«create»", 1254, 957, 14)
c.arrow(
    [(1395, 1030), (1395, 1090), (145, 1090), (145, 712)], "dep", "«use»  (Device arayüzünü uygular)", 760, 1082, 14
)

c.note(
    30,
    380,
    520,
    [
        "Top (○): bileşenin SAĞLADIĞI arayüz.",
        "Soket (◡): bileşenin GEREK duyduğu arayüz.",
        "Uygulama çekirdeği yalnızca portları bilir;",
        "SQLite, kanal ve satıcı kodu altyapıda kalır.",
    ],
) if False else None
c.note(
    30,
    40,
    500,
    [
        "Top (○) sağlanan, soket (◡) gereken arayüz.",
        "Çekirdek yalnızca portları bilir; SQLite,",
        "kanallar ve satıcı kodu altyapıda kalır",
        "(Dependency Inversion).",
    ],
)

p = c.save("bilesen", OUT)
if __name__ == "__main__":
    from umlkit import render_png

    render_png([p])
