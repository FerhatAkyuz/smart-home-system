"""UML Dağıtım diyagramı — düğümler, çalışma ortamları, yapıtlar."""

import pathlib

from umlkit import AMBER_FILL, INK, SOFT, TEAL_FILL, Canvas

OUT = pathlib.Path(__file__).resolve().parents[1]
c = Canvas(1500, 880)
D = 18  # 3B derinlik


def node(x, y, w, h, stereo, name, fill="#F4F6F8"):
    c.out.append(
        f'<path d="M{x} {y} L{x + D} {y - D} L{x + w + D} {y - D} L{x + w + D} {y + h - D} L{x + w} {y + h} Z" '
        f'fill="#E4E8EE" stroke="{INK}" stroke-width="2"/>'
        f'<line x1="{x + w}" y1="{y}" x2="{x + w + D}" y2="{y - D}" stroke="{INK}" stroke-width="2"/>'
    )
    c.rect(x, y, w, h, fill=fill, sw=2)
    c.text(x + 16, y + 26, stereo, 14, anchor="start", fill=SOFT)
    c.text(x + 16, y + 48, name, 17, 700, anchor="start")


def artifact(x, y, w, name, rows=(), fill="#fff"):
    h = 54 + 20 * len(rows)
    c.rect(x, y, w, h, fill=fill, sw=1.8)
    fx, fy = x + w - 26, y + 10  # belge simgesi
    c.out.append(
        f'<path d="M{fx} {fy} L{fx + 11} {fy} L{fx + 16} {fy + 5} L{fx + 16} {fy + 20} L{fx} {fy + 20} Z" '
        f'fill="#fff" stroke="{INK}" stroke-width="1.4"/>'
    )
    c.text(x + 12, y + 22, "«artifact»", 13, anchor="start", fill=SOFT)
    c.text(x + 12, y + 42, name, 15, 700, anchor="start")
    for i, r in enumerate(rows):
        c.text(x + 12, y + 64 + i * 20, r, 14, anchor="start", fill=SOFT)
    return h


# istemci
node(40, 120, 300, 230, "«device»", "İstemci cihazı")
node(60, 200, 260, 130, "«executionEnvironment»", "Web tarayıcısı", fill="#fff")
c.text(80, 290, "Chrome · Safari · mobil", 14, anchor="start", fill=SOFT)
c.text(80, 312, "web/static (SPA) çalışır", 14, anchor="start", fill=SOFT)

# ev sunucusu
node(470, 60, 980, 600, "«device»", "Ev sunucusu (Raspberry Pi / PC)")
node(500, 140, 640, 500, "«executionEnvironment»", "Docker konteyneri: smarthome", fill="#fff")
node(530, 220, 580, 390, "«executionEnvironment»", "Python 3.12 · uvicorn (ASGI)", fill=TEAL_FILL)
artifact(560, 300, 250, "smarthome (wheel)", ["api · application", "domain · infrastructure"])
artifact(840, 300, 240, "web/static", ["index.html · app.js", "style.css"])
artifact(560, 440, 250, "Simülatör", ["asyncio arka plan görevi", "tick = 2 sn"])
artifact(840, 440, 240, "requirements.lock", ["hash'li bağımlılıklar"])
node(1190, 140, 230, 230, "«executionEnvironment»", "Docker volume", fill="#fff")
artifact(1210, 220, 190, "home.db", ["SQLite · WAL", "/data/home.db"], fill=AMBER_FILL)
c.line(1110, 330, 1210, 330, INK, 2)
c.text(1165, 318, "SQLite", 14, fill=SOFT, halo=True)

# iletişim yolları
c.line(320, 265, 530, 265, INK, 2)
c.text(410, 252, "«HTTP / WS»", 14, fill=SOFT, halo=True)
c.text(410, 288, ":8000", 14, fill=SOFT, halo=True)

node(40, 520, 300, 140, "«device»", "Akıllı cihazlar")
c.text(56, 600, "sensör · ampul · termostat", 14, anchor="start", fill=SOFT)
c.text(56, 622, "(projede simüle edilir)", 14, anchor="start", fill=SOFT, italic=True)
c.line(340, 590, 530, 590, INK, 2, dash=True)
c.text(420, 578, "«Zigbee / MQTT»", 14, fill=SOFT, halo=True)
c.text(420, 612, "(gelecek iş)", 14, fill=SOFT, italic=True, halo=True)

node(1130, 730, 300, 120, "«device»", "Bildirim sağlayıcısı")
c.text(1146, 808, "push · e-posta · SMS", 14, anchor="start", fill=SOFT)
c.text(1146, 830, "(SimulatedChannel)", 14, anchor="start", fill=SOFT, italic=True)
c.path("M1000 610 L1000 790 L1130 790", dash=True, stroke=INK)
c.text(1010, 760, "«HTTPS» (gelecek)", 14, anchor="start", fill=SOFT, halo=True)

c.note(
    40,
    720,
    640,
    [
        "docker compose up: 8000 portu açılır, /data kalıcı volume'a bağlanır.",
        "Sağlık denetimi: /api/health · yeniden başlatma: unless-stopped.",
    ],
)

p = c.save("dagitim", OUT)
if __name__ == "__main__":
    from umlkit import render_png

    render_png([p])
