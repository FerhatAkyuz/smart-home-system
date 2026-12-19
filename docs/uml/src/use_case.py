"""UML Use Case diyagramı (SVG) — Akıllı Ev Sistemi v1.3.

Gerçek UML notasyonu: çöp adam aktörler, sistem sınırı, elips kullanım
senaryoları, aktör kalıtımı (içi boş üçgen), «include» / «extend» (kesikli,
açık uçlu ok; extend koşulu süslü parantezde).
"""

import math
import pathlib

W, H = 1664, 800
INK, SOFT, LINE = "#161B24", "#4A5262", "#8A93A3"
TEAL, AMBER = "#1E6E65", "#9A5B00"
FONT = "Inter, Arial, sans-serif"

out: list[str] = []


def text(x, y, s, size=20, weight=400, fill=INK, anchor="middle", italic=False):
    style = ' font-style="italic"' if italic else ""
    out.append(
        f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
        f'fill="{fill}" text-anchor="{anchor}"{style}>{s}</text>'
    )


def actor(x, y, label, sub=None):
    """y = başın merkezi."""
    out.append(f'<circle cx="{x}" cy="{y}" r="13" fill="none" stroke="{INK}" stroke-width="2.5"/>')
    out.append(f'<line x1="{x}" y1="{y + 13}" x2="{x}" y2="{y + 50}" stroke="{INK}" stroke-width="2.5"/>')
    out.append(f'<line x1="{x - 24}" y1="{y + 26}" x2="{x + 24}" y2="{y + 26}" stroke="{INK}" stroke-width="2.5"/>')
    out.append(f'<line x1="{x}" y1="{y + 50}" x2="{x - 20}" y2="{y + 80}" stroke="{INK}" stroke-width="2.5"/>')
    out.append(f'<line x1="{x}" y1="{y + 50}" x2="{x + 20}" y2="{y + 80}" stroke="{INK}" stroke-width="2.5"/>')
    text(x, y + 106, label, 20, 600)
    if sub:
        text(x, y + 130, sub, 17, 400, SOFT)


UC = {}


def usecase(key, x, y, label, w=270, color=TEAL):
    UC[key] = (x, y, w / 2, 26)
    out.append(f'<ellipse cx="{x}" cy="{y}" rx="{w / 2}" ry="26" fill="#FFFFFF" stroke="{color}" stroke-width="2.5"/>')
    text(x, y + 7, label, 19, 500)


def edge_point(key, tx, ty):
    """Elips kenarında, (tx,ty) yönündeki nokta."""
    x, y, rx, ry = UC[key]
    a = math.atan2(ty - y, tx - x)
    # elips parametrik: noktanın açısını elipse göre ölçekle
    t = math.atan2(math.sin(a) / ry, math.cos(a) / rx)
    return x + rx * math.cos(t), y + ry * math.sin(t)


def assoc(px, py, key):
    ex, ey = edge_point(key, px, py)
    out.append(f'<line x1="{px}" y1="{py}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{LINE}" stroke-width="2"/>')


def dashed_arrow(src, dst, label, cond=None, label_dx=0, label_dy=-10):
    sx, sy = UC[src][:2]
    dx_, dy_ = UC[dst][:2]
    x1, y1 = edge_point(src, dx_, dy_)
    x2, y2 = edge_point(dst, sx, sy)
    out.append(
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{SOFT}" '
        f'stroke-width="2" stroke-dasharray="9 6" marker-end="url(#open)"/>'
    )
    mx, my = (x1 + x2) / 2 + label_dx, (y1 + y2) / 2 + label_dy
    if label:
        text(mx, my, label, 17, 600, SOFT)
    if cond:
        text(mx, my + 20, cond, 16, 400, SOFT, italic=True)


def generalization(x, y_child_top, y_parent_bottom):
    """Çocuktan ebeveyne, ebeveyn tarafında içi boş üçgen."""
    out.append(
        f'<line x1="{x}" y1="{y_child_top}" x2="{x}" y2="{y_parent_bottom + 16}" stroke="{INK}" stroke-width="2"/>'
    )
    out.append(
        f'<polygon points="{x},{y_parent_bottom} {x - 11},{y_parent_bottom + 18} {x + 11},{y_parent_bottom + 18}" '
        f'fill="#FFFFFF" stroke="{INK}" stroke-width="2"/>'
    )


out.append(
    '<defs><marker id="open" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="12" markerHeight="12" '
    f'orient="auto-start-reverse"><path d="M1,1 L11,6 L1,11" fill="none" stroke="{SOFT}" stroke-width="1.8"/>'
    "</marker></defs>"
)

# sistem sınırı
BX1, BY1, BX2, BY2 = 210, 18, 1440, 785
out.append(
    f'<rect x="{BX1}" y="{BY1}" width="{BX2 - BX1}" height="{BY2 - BY1}" rx="14" fill="#FBF9F4" '
    f'stroke="{INK}" stroke-width="2.5"/>'
)
text(BX1 + 22, BY1 + 34, "Akıllı Ev Sistemi", 22, 700, INK, anchor="start")

# --- birincil aktörlerin senaryoları (sütun A)
A = 430
rows = [
    ("uc01", 85, "Cihaz kontrol et"),
    ("uc03", 145, "Sahne uygula"),
    ("uc08", 205, "Enerji raporu görüntüle"),
    ("uc02", 285, "İşlemi geri al / yinele"),
    ("uc05", 345, "Otomasyon kuralı tanımla"),
    ("uc06", 405, "Alarmı kur / kapat"),
    ("uc14", 465, "Evde / dışarıda bildir"),
    ("uc15", 525, "Geçmiş durumu sorgula"),
    ("uc09", 610, "Cihaz / oda ekle"),
    ("uc10", 670, "Kullanıcı yönet"),
    ("uc16", 730, "Denetim kaydını incele"),
]
for key, y, label in rows:
    usecase(key, A, y, label, w=290)

# --- dahil edilen / genişleten senaryolar (sütun B)
B = 805
usecase("auth", B, 150, "Kimlik ve yetki doğrula", w=270, color=SOFT)
usecase("pin", B, 405, "PIN doğrula", w=200, color=SOFT)
usecase("autoarm", 855, 465, "Alarmı otomatik kur", w=250, color=SOFT)

# --- sistem tarafından başlatılan senaryolar (sütun C)
C1, C2 = 1060, 1295
usecase("uc11", C2, 120, "Sensör verisi bildir", w=250, color=AMBER)
usecase("alarm", C1, 285, "Alarmı tetikle", w=210, color=AMBER)
usecase("uc12", C2, 420, "Kuralları değerlendir", w=250, color=AMBER)
usecase("uc13", C2, 670, "Bildirim gönder", w=230, color=AMBER)

# --- aktörler
ML, MA, MO = 100, 355, 610  # baş merkezleri: Misafir, Aile Üyesi, Ev Sahibi
actor(95, 92, "Misafir", "guest")
actor(95, ML + 255, "Aile Üyesi", "member")
actor(95, MO, "Ev Sahibi", "admin")
generalization(95, MA - 18, ML + 140)  # Aile Üyesi ──▷ Misafir
generalization(95, MO - 18, MA + 140)  # Ev Sahibi ──▷ Aile Üyesi

RX = 1560
actor(RX, 80, "Sensör", "simülatör / cihaz")
actor(RX, 330, "Zamanlayıcı", "saat olayı")
actor(RX, 590, "Bildirim", "push · e-posta · SMS")

# birincil ilişkiler (aktörün omzundan)
for k in ("uc01", "uc03", "uc08"):
    assoc(122, 92 + 26, k)
for k in ("uc02", "uc05", "uc06", "uc14", "uc15"):
    assoc(122, MA + 26, k)
for k in ("uc09", "uc10", "uc16"):
    assoc(122, MO + 26, k)
# ikincil aktörler
assoc(RX - 27, 80 + 26, "uc11")
assoc(RX - 27, 330 + 26, "uc12")
assoc(RX - 27, 590 + 26, "uc13")

# include / extend
dashed_arrow("uc01", "auth", "«include»", label_dx=-6, label_dy=-12)
dashed_arrow("uc03", "auth", "«include»", label_dx=0, label_dy=26)
dashed_arrow("uc06", "pin", "«include»", label_dy=-10)
dashed_arrow("autoarm", "uc14", "«extend»", label_dx=0, label_dy=-12)
text(650, 492, "{son kişi çıktıysa}", 16, 400, SOFT, italic=True)
dashed_arrow("alarm", "uc11", "", label_dx=0)
text(1088, 200, "«extend»", 17, 600, SOFT, anchor="end")
text(1088, 220, "{alarm kurulu}", 16, 400, SOFT, anchor="end", italic=True)
dashed_arrow("uc11", "uc12", "", label_dx=0)
text(1307, 280, "«include»", 17, 600, SOFT, anchor="start")
dashed_arrow("alarm", "uc13", "", label_dx=0)
text(1140, 485, "«include»", 17, 600, SOFT, anchor="end")
dashed_arrow("uc13", "uc12", "", label_dx=0)
text(1307, 540, "«extend»", 17, 600, SOFT, anchor="start")
text(1307, 560, "{notify eylemi}", 16, 400, SOFT, anchor="start", italic=True)

# not kutusu (UML note)
nx, ny = 1010, 760
text(B, 200, "(tüm aktör senaryoları dahil eder)", 16, 400, SOFT, italic=True)

svg = (
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
    f'<rect width="{W}" height="{H}" fill="#F4F1EA"/>' + "".join(out) + "</svg>"
)
open(pathlib.Path(__file__).parent.parent / "use-case.svg", "w", encoding="utf-8").write(svg)
print(len(svg), "bytes,", len(out), "elements")
