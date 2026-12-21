"""UML Sıralama diyagramı — sahne uygula ve geri al (Command + Memento)."""

import pathlib

from umlkit import AMBER_FILL, INK, SOFT, TEAL_FILL, Canvas

OUT = pathlib.Path(__file__).resolve().parents[1]
c = Canvas(1490, 1310)
L = {"u": 70, "f": 240, "ss": 420, "inv": 600, "mc": 790, "cmd": 1000, "ds": 1195, "bus": 1385}
TOP, BOTTOM = 40, 1290


def head(key, name, y=TOP, actor=False, fill=TEAL_FILL):
    x = L[key]
    if actor:
        c.out.append(f'<circle cx="{x}" cy="{y + 12}" r="11" fill="none" stroke="{INK}" stroke-width="2.2"/>')
        c.line(x, y + 23, x, y + 50, INK, 2.2)
        c.line(x - 20, y + 33, x + 20, y + 33, INK, 2.2)
        c.line(x, y + 50, x - 16, y + 72, INK, 2.2)
        c.line(x, y + 50, x + 16, y + 72, INK, 2.2)
        c.text(x, y + 94, name, 16, 600)
        y0 = y + 104
    else:
        w = 170
        c.rect(x - w / 2, y, w, 64, fill=fill, rx=4)
        rows = name.split("\n")
        for i, r in enumerate(rows):
            c.text(x, y + 28 + i * 20 - (len(rows) - 1) * 8, r, 15, 600)
        y0 = y + 64
    c.line(x, y0, x, BOTTOM, SOFT, 1.5, dash=True)


def act(key, y1, y2, dx=0):
    c.rect(L[key] - 7 + dx, y1, 14, y2 - y1, fill="#fff", stroke=INK, sw=1.6)


def msg(a, b, y, label, kind="sync"):
    xa, xb = L[a], L[b]
    x1, x2 = (xa + 7, xb - 7) if xa < xb else (xa - 7, xb + 7)
    c.arrow([(x1, y), (x2, y)], kind, label, (x1 + x2) / 2, y - 8, 15)


def self_msg(key, y, label, dx=7):
    x = L[key] + dx
    c.path(f"M{x} {y} L{x + 40} {y} L{x + 40} {y + 22} L{x + 14} {y + 22}", marker="m-sync")
    c.text(x + 48, y + 16, label, 15, anchor="start", halo=True)


head("u", "Kullanıcı", actor=True)
head("f", ":SmartHome\nFacade")
head("ss", ":SceneService")
head("inv", ":Command\nInvoker")
head("ds", ":DeviceService")
head("bus", ":EventBus")

# ---- 1. sahneyi uygula ----
c.text(20, 182, "1  Sahneyi uygula", 16, 700, anchor="start", fill=SOFT)
act("u", 200, 690)
act("f", 215, 675)
act("ss", 245, 662)
msg("u", "f", 215, 'activate_scene("film")')
msg("f", "ss", 245, "activate(id, actor)")
c.arrow([(L["ss"] + 7, 290), (L["mc"] - 85, 290)], "reply", "«create»", (L["ss"] + L["mc"] - 85) / 2, 282, 15)
head("mc", "m:MacroCommand", y=258, fill=AMBER_FILL)
c.text(L["mc"], 345, "best_effort = True", 14, fill=SOFT, italic=True, halo=True)
c.arrow([(L["ss"] + 7, 375), (L["cmd"] - 85, 375)], "reply", "«create» ×N", (L["mc"] + L["cmd"]) / 2 - 40, 367, 15)
head("cmd", "c[i]:SetAttribute\nCommand", y=343, fill=AMBER_FILL)
act("inv", 435, 645)
msg("ss", "inv", 435, "execute(m, actor)")
act("mc", 460, 600)
msg("inv", "mc", 460, "execute()")
c.frame(770, 474, 700, 136, "loop", "[her c[i] için]")
act("cmd", 522, 585)
msg("mc", "cmd", 526, "execute()")
act("ds", 552, 572)
msg("cmd", "ds", 552, "writable_state() · set_attribute()")
c.text(L["cmd"] + 14, 598, "_before ← önceki değerler", 14, anchor="start", fill=SOFT, italic=True, halo=True)
self_msg("inv", 620, "undo yığınına ekle")
msg("ss", "bus", 662, "publish(SceneActivated)", "async")
c.arrow([(L["f"] - 7, 688), (L["u"] + 7, 688)], "reply", "CommandRecord", (L["u"] + L["f"]) / 2, 682, 15)

# ---- 2. geri al ----
c.line(20, 730, 1470, 730, SOFT, 1, dash=True)
c.text(20, 758, "2  Geri al", 16, 700, anchor="start", fill=SOFT)
act("u", 780, 1190)
act("f", 795, 1175)
act("inv", 825, 1160)
msg("u", "f", 795, "undo()")
msg("f", "inv", 825, "undo(actor)")
c.text(L["f"] + 12, 848, "[CONTROL_DEVICES ✓]", 14, anchor="start", fill=SOFT, italic=True, halo=True)
act("mc", 870, 920)
msg("inv", "mc", 870, "check_undo()")
c.text(L["mc"] + 14, 912, "cihaz bu arada değiştiyse", 14, anchor="start", fill=SOFT, italic=True, halo=True)
c.frame(520, 940, 950, 210, "alt", "[çakışma yok]", sections=[(1095, "[başkası değiştirmiş]")])
act("mc", 985, 1080)
msg("inv", "mc", 985, "undo()")
c.frame(770, 994, 700, 91, "loop", "[ters sırada]")
act("cmd", 1040, 1070)
msg("mc", "cmd", 1040, "undo()")
msg("cmd", "ds", 1062, "restore_state(_before)")
c.arrow(
    [(L["inv"] - 7, 1135), (L["f"] + 7, 1135)], "reply", "UndoConflictError (409)", (L["f"] + L["inv"]) / 2, 1127, 15
)
c.arrow([(L["f"] - 7, 1188), (L["u"] + 7, 1188)], "reply", "GERİ AL kaydı", (L["u"] + L["f"]) / 2, 1182, 15)
c.note(1040, 1185, 420, ["Command: execute/undo nesnede.", "Memento: _before/_after durum anlık görüntüsü."])

p = c.save("sira-sahne", OUT)
if __name__ == "__main__":
    from umlkit import render_png

    render_png([p])
