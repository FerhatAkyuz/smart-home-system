"""UML Paket diyagramı — katmanlar ve ölçülen «import» bağımlılıkları."""

import pathlib

from umlkit import AMBER_FILL, SOFT, TEAL_FILL, Canvas

OUT = pathlib.Path(__file__).resolve().parents[1]
c = Canvas(1500, 900)


def package(x, y, w, h, name, fill="#fff", tab_w=None, sub=None):
    tw = tab_w or max(120, len(name) * 11 + 30)
    c.rect(x, y, tw, 30, fill=fill, sw=2)
    c.rect(x, y + 30, w, h - 30, fill=fill, sw=2)
    c.text(x + 12, y + 21, name, 16, 700, anchor="start")
    if sub:
        c.text(x + tw + 10, y + 21, sub, 14, anchor="start", fill=SOFT, italic=True)


def small(x, y, name, w=170, fill="#fff"):
    c.rect(x, y, 56, 16, fill=fill, sw=1.5)
    c.rect(x, y + 16, w, 40, fill=fill, sw=1.5)
    c.text(x + w / 2, y + 42, name, 15, 600)


def imp(pts, label, lx, ly, anchor="middle"):
    c.arrow(pts, "dep", label, lx, ly, 14, lanchor=anchor)


package(20, 20, 1460, 860, "smarthome", fill="#FAFBFC")

package(560, 80, 380, 150, "api", TEAL_FILL, sub="sunum katmanı")
small(580, 140, "routers", 160, "#fff")
small(760, 140, "websocket · errors", 160, "#fff")

package(80, 300, 980, 260, "application", TEAL_FILL, sub="kullanım senaryoları · desenler")
names = [
    "access",
    "commands",
    "scenes",
    "automation",
    "energy",
    "security",
    "notifications",
    "facade",
    "event_bus",
    "ports «interface»",
]
for i, n in enumerate(names):
    small(95 + (i % 5) * 192, 360 + (i // 5) * 90, n, 180, "#fff" if n != "ports «interface»" else "#EEF1F5")

package(400, 680, 420, 160, "domain", AMBER_FILL, sub="0 dış bağımlılık")
small(420, 740, "devices · home", 180, "#fff")
small(620, 740, "security · users · events", 180, "#fff")

package(1120, 300, 330, 420, "infrastructure", "#EEF1F5", sub="adaptörler")
for i, n in enumerate(["persistence", "vendors", "channels", "simulation", "plugins · factory", "container (DI)"]):
    small(1140, 360 + i * 58, n, 290, "#fff")

# bağımlılıklar (import sayıları ölçüldü: grep "from smarthome.<paket>")
imp([(750, 230), (750, 298)], "«import» 6", 760, 270, "start")
imp([(560, 210), (42, 210), (42, 770), (398, 770)], "«import» 8", 52, 650, "start")
imp([(940, 180), (1285, 180), (1285, 298)], "«import» 5  (container, config)", 1110, 170)
imp([(560, 560), (560, 678)], "«import» 56", 570, 625, "start")
imp([(1120, 500), (1062, 500)], "«import» 29", 1090, 490)
c.text(1090, 520, "(portları uygular)", 13, fill=SOFT, italic=True, halo=True)
imp([(1285, 720), (1285, 760), (822, 760)], "«import» 19", 1050, 752)

c.note(
    900,
    780,
    560,
    [
        "Okların hepsi içe doğru: domain hiçbir pakete bağlı değil,",
        "application yalnızca domain'e. Kural tests/architecture",
        "içindeki AST testleriyle CI'da korunur.",
    ],
)

p = c.save("paket", OUT)
if __name__ == "__main__":
    from umlkit import render_png

    render_png([p])
