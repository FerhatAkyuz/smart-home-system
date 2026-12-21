"""UML Sıralama diyagramı — alarmı kur ve izinsiz giriş (UC-06, UC-07)."""

import pathlib

from umlkit import AMBER_FILL, INK, SOFT, TEAL_FILL, Canvas

OUT = pathlib.Path(__file__).resolve().parents[1]
c = Canvas(1500, 1250)

L = {  # lifeline adı → x
    "u": 80,
    "px": 255,
    "f": 430,
    "ss": 605,
    "sm": 780,
    "bus": 955,
    "re": 1130,
    "ns": 1300,
    "sen": 1440,
}
TOP, BOTTOM = 40, 1225


def head(key, name, actor=False, fill=TEAL_FILL):
    x = L[key]
    if actor:
        c.out.append(f'<circle cx="{x}" cy="{TOP + 12}" r="11" fill="none" stroke="{INK}" stroke-width="2.2"/>')
        c.line(x, TOP + 23, x, TOP + 50, INK, 2.2)
        c.line(x - 20, TOP + 33, x + 20, TOP + 33, INK, 2.2)
        c.line(x, TOP + 50, x - 16, TOP + 72, INK, 2.2)
        c.line(x, TOP + 50, x + 16, TOP + 72, INK, 2.2)
        c.text(x, TOP + 94, name, 16, 600)
        y0 = TOP + 104
    else:
        w = 160
        c.rect(x - w / 2, TOP, w, 64, fill=fill, rx=4)
        rows = name.split("\n")
        for i, r in enumerate(rows):
            c.text(x, TOP + 28 + i * 20 - (len(rows) - 1) * 8, r, 15, 600)
        y0 = TOP + 64
    c.line(x, y0, x, BOTTOM, SOFT, 1.5, dash=True)


head("u", "Aile Üyesi", actor=True)
head("px", ":Authorization\nProxy")
head("f", ":SmartHome\nFacade")
head("ss", ":Security\nService")
head("sm", ":Security\nSystem", fill=AMBER_FILL)
head("bus", ":EventBus")
head("re", ":RuleEngine")
head("ns", ":Notification\nService")
head("sen", "Sensör", actor=True)


def act(key, y1, y2, dx=0):
    c.rect(L[key] - 7 + dx, y1, 14, y2 - y1, fill="#fff", stroke=INK, sw=1.6)


def msg(a, b, y, label, kind="sync", dxa=7, dxb=-7):
    xa, xb = L[a], L[b]
    if xa < xb:
        x1, x2 = xa + dxa, xb + dxb
    else:
        x1, x2 = xa - 7, xb + 7
    c.arrow([(x1, y), (x2, y)], kind, label, (x1 + x2) / 2, y - 8, 15)


def self_msg(key, y, label, dx=7):
    x = L[key] + dx
    c.path(f"M{x} {y} L{x + 40} {y} L{x + 40} {y + 22} L{x + 14} {y + 22}", marker="m-sync")
    c.text(x + 48, y + 16, label, 15, anchor="start", halo=True)


# --- Bölüm 1: alarmı kur ---
c.text(20, 182, "1  Alarmı kur", 16, 700, anchor="start", fill=SOFT)
act("u", 200, 560)
act("px", 215, 545)
act("f", 245, 530)
act("ss", 275, 530)
act("sm", 305, 440)
c.arrow(
    [(L["u"] + 7, 215), (L["px"] - 7, 215)],
    "sync",
    'arm_security("away", "1234")',
    L["u"] + 14,
    207,
    15,
    lanchor="start",
)
msg("px", "f", 245, "arm_security(...)")
c.text(L["px"] + 12, 268, "[MANAGE_SECURITY ✓]", 14, anchor="start", fill=SOFT, italic=True, halo=True)
msg("f", "ss", 275, 'arm("away", pin)')
msg("ss", "sm", 305, "arm_away(pin)")
self_msg("sm", 325, "_verify(pin)")
# alt parçası
c.frame(640, 365, 470, 125, "alt", "[PIN doğru]", sections=[(435, "[PIN hatalı]")])
self_msg("sm", 395, "→ ArmingState (30 sn)")
c.arrow(
    [(L["sm"] - 7, 470), (L["ss"] + 7, 470)],
    "reply",
    "InvalidPinError",
    (L["sm"] + L["ss"]) / 2 + 60,
    462,
    15,
    lanchor="start",
)
msg("ss", "bus", 515 + 7, "publish_all(SecurityModeChanged)", "async", dxb=-7)
c.arrow([(L["bus"] + 7, 532), (L["ns"] - 7, 532)], "async", "SecurityModeChanged", (L["bus"] + L["ns"]) / 2, 524, 15)
c.arrow([(L["f"] - 7, 545), (L["px"] + 7, 545)], "reply")
c.arrow([(L["px"] - 7, 558), (L["u"] + 7, 558)], "reply", "durum (ARMING)", (L["u"] + L["px"]) / 2, 552, 15)
c.note(990, 568, 330, ["30 sn sonra tick() →", "ArmedAwayState (çıkış gecikmesi)"])

# --- Bölüm 2: izinsiz giriş ---
c.line(20, 640, 1480, 640, SOFT, 1, dash=True)
c.text(20, 668, "2  İzinsiz giriş", 16, 700, anchor="start", fill=SOFT)
act("bus", 690, 760)
act("ss", 712, 1180)
act("sm", 742, 800)
c.arrow(
    [(L["sen"] - 7, 690), (L["bus"] + 7, 690)],
    "async",
    "SensorReported(motion=True)",
    (L["bus"] + L["sen"]) / 2 + 40,
    682,
    15,
)
c.arrow([(L["bus"] - 7, 712), (L["ss"] + 7, 712)], "async", "_on_sensor(event)", (L["ss"] + L["bus"]) / 2, 704, 15)
msg("ss", "sm", 742, 'handle_sensor("motion_sensor", True)')
self_msg("sm", 765, "_intrusion() → PendingState (20 sn)")

c.frame(560, 830, 600, 150, "opt", "[20 sn içinde doğru PIN girilmedi]")
act("sm", 880, 950)
msg("ss", "sm", 880, "tick()")
self_msg("sm", 903, "_trigger() → TriggeredState")

act("bus", 1010, 1120)
msg("ss", "bus", 1010, "publish_all(AlarmTriggered)", "async")
c.frame(900, 1040, 590, 160, "par", None, sections=[(1120, None)])
act("re", 1075, 1105)
c.arrow(
    [(L["bus"] + 7, 1075), (L["re"] - 7, 1075)], "async", "on_event(AlarmTriggered)", (L["bus"] + L["re"]) / 2, 1067, 15
)
c.text(L["re"] + 14, 1100, "«Panik» sahnesi", 14, anchor="start", fill=SOFT, italic=True)
act("ns", 1150, 1185)
c.arrow(
    [(L["bus"] + 7, 1150), (L["ns"] - 7, 1150)],
    "async",
    "AlarmTriggered (CRITICAL)",
    (L["bus"] + L["ns"]) / 2,
    1142,
    15,
)
c.text(L["ns"] - 12, 1177, "SMS + push", 14, anchor="end", fill=SOFT, italic=True)
c.note(
    40,
    900,
    420,
    ["Durum makinesi olayları biriktirir;", "SecurityService _flush() ile", "EventBus'a yayınlar (Domain Events)."],
)

p = c.save("sira-alarm", OUT)
if __name__ == "__main__":
    from umlkit import render_png

    render_png([p])
