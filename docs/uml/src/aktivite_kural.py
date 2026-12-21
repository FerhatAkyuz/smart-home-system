"""UML Aktivite diyagramı — kural motoru bir olayı işler (kulvarlı)."""

import pathlib

from umlkit import AMBER_FILL, INK, SOFT, TEAL_FILL, Canvas

OUT = pathlib.Path(__file__).resolve().parents[1]
W, H = 1320, 1440
c = Canvas(W, H)

# kulvarlar
LANES = [("EventBus", 0, 290), ("RuleEngine", 290, 960), ("ActionExecutor · Scheduler", 960, W)]
for name, x1, x2 in LANES:
    c.rect(x1 + 1, 1, x2 - x1 - 2, H - 2, fill="none", stroke=INK, sw=1.6)
    c.rect(x1 + 1, 1, x2 - x1 - 2, 46, fill="#EEF1F5", stroke=INK, sw=1.6)
    c.text((x1 + x2) / 2, 31, name, 17, 700)


def action(x, y, rows, w=300, fill=TEAL_FILL):
    rows = rows if isinstance(rows, list) else [rows]
    h = 24 * len(rows) + 22
    c.rect(x - w / 2, y - h / 2, w, h, fill=fill, rx=16)
    for i, r in enumerate(rows):
        c.text(x, y - (len(rows) - 1) * 12 + i * 24 + 6, r, 16)
    return h / 2


def diamond(x, y, s=22):
    c.out.append(
        f'<path d="M{x} {y - s} L{x + s} {y} L{x} {y + s} L{x - s} {y} Z" fill="#fff" stroke="{INK}" stroke-width="2"/>'
    )


def guard(x, y, s, anchor="start"):
    c.text(x, y, s, 15, fill=SOFT, italic=True, anchor=anchor, halo=True)


A = lambda pts: c.arrow(pts, "async")  # noqa: E731
X = 625  # RuleEngine kulvarı ekseni

# başlangıç + olay
c.out.append(f'<circle cx="145" cy="95" r="13" fill="{INK}"/>')
A([(145, 108), (145, 147)])
action(145, 175, ["DomainEvent", "yayınla"], 220)
A([(145, 203), (145, 245), (X - 24, 245)])
diamond(X, 245)
guard(X + 30, 236, "[RuleFired]")
A([(X + 22, 245), (870, 245)])
# akış sonu ⊗
c.out.append(f'<circle cx="884" cy="245" r="13" fill="#fff" stroke="{INK}" stroke-width="2"/>')
c.line(875, 236, 893, 254, INK, 2)
c.line(893, 236, 875, 254, INK, 2)
guard(X + 12, 290, "[değil]")
A([(X, 267), (X, 302)])
action(X, 330, "candidates(event.topic)")
A([(X, 352), (X, 398)])
diamond(X, 420)  # birleşim (merge)
A([(X, 442), (X, 478)])
diamond(X, 500)  # karar: kural kaldı mı
guard(X - 30, 490, "[kural kalmadı]", "end")
A([(X - 22, 500), (412, 500)])
c.out.append(
    f'<circle cx="398" cy="500" r="14" fill="#fff" stroke="{INK}" stroke-width="2"/><circle cx="398" cy="500" r="8" fill="{INK}"/>'
)
guard(X + 12, 545, "[sıradaki kural]")
A([(X, 522), (X, 572)])
action(X, 595, "kuralı al")
A([(X, 617), (X, 668)])
diamond(X, 690)
guard(X + 30, 682, "[pasif ∨ eşleşmez ∨ beklemede]")
c.path(f"M{X + 22} 690 L940 690 L940 420 L{X + 24} 420", marker="m-open")
guard(X + 12, 735, "[uygun]")
A([(X, 712), (X, 762)])
action(X, 795, ["RuleContext oluştur", "(olay, cihaz durumu, mod, saat)"], 330)
A([(X, 828), (X, 878)])
diamond(X, 900)
guard(X + 30, 892, "[koşul sağlanmadı]")
c.path(f"M{X + 22} 900 L940 900 L940 690", marker=None)
guard(X + 12, 945, "[True]")
A([(X, 922), (X, 970)])
action(X, 1000, ["last_fired_at, fire_count", "güncelle · kaydet"], 300, AMBER_FILL)
A([(X + 150, 1000), (995, 1000), (995, 1065)])

# genişleme bölgesi: her eylem
c.rect(985, 1065, 320, 300, fill="none", stroke=SOFT, sw=1.6, rx=18, dash=True)
c.text(1000, 1090, "«iterative» her eylem", 15, 700, anchor="start", fill=SOFT)
XE = 1145
A([(XE, 1100), (XE, 1118)])
c.line(995, 1065, 995, 1100, SOFT, 2)
c.line(995, 1100, XE, 1100, SOFT, 2)
diamond(XE, 1140)
guard(XE - 28, 1185, "[delay > 0]", "end")
guard(XE + 28, 1185, "[delay = 0]")
A([(XE - 22, 1140), (1060, 1140), (1060, 1205)])
A([(XE + 22, 1140), (1235, 1140), (1235, 1205)])
action(1060, 1235, ["schedule_task", "(gecikmeli)"], 130)
action(1235, 1235, ["execute", "(action)"], 120)
guard(1225, 1300, "hata → errors[]", "end")
A([(1060, 1265), (1060, 1330), (XE - 14, 1330)])
A([(1235, 1265), (1235, 1330), (XE + 14, 1330)])
diamond(XE, 1330, 14)
A([(XE, 1365), (XE, 1395), (X + 160, 1395)])
c.line(XE, 1344, XE, 1365, SOFT, 2)
action(X, 1395, ["RuleFired yayınla", "log'a yaz"], 320)
c.path(f"M{X - 160} 1395 L340 1395 L340 420 L{X - 24} 420", marker="m-open")

p = c.save("aktivite-kural", OUT)
if __name__ == "__main__":
    from umlkit import render_png

    render_png([p])
