"""UML Durum makinesi diyagramı — SecuritySystem (State deseni)."""

import pathlib

from umlkit import AMBER_FILL, INK, SOFT, TEAL_FILL, Canvas

OUT = pathlib.Path(__file__).resolve().parents[1]
c = Canvas(1400, 960)


def state(x, y, w, h, name, rows=(), fill=TEAL_FILL):
    c.rect(x, y, w, h, fill=fill, rx=18)
    c.text(x + w / 2, y + 28, name, 17, 700)
    if rows:
        c.line(x, y + 42, x + w, y + 42, INK, 1.5)
        c.lines(x + 14, y + 66, rows, 15, anchor="start", fill=SOFT)


# bileşik durum
c.rect(380, 60, 1000, 800, fill="#FAFBFC", rx=24, sw=2)
c.text(400, 92, "Etkin", 18, 700, anchor="start")
c.text(470, 92, "(bileşik durum)", 15, anchor="start", fill=SOFT, italic=True)

state(60, 380, 220, 90, "DISARMED", ["entry / sayaçları sıfırla"])
state(640, 110, 330, 120, "ARMING", ["entry / deadline = now + 30 sn", "do / çıkış gecikmesi"], AMBER_FILL)
state(420, 400, 270, 90, "ARMED_HOME", ["iç hareket serbest"])
state(1040, 400, 290, 90, "ARMED_AWAY", ["hareket + kapı izlenir"])
state(420, 700, 290, 110, "PENDING", ["entry / deadline = now + 20 sn", "do / giriş gecikmesi"], AMBER_FILL)
state(1000, 700, 330, 110, "TRIGGERED", ["entry / AlarmTriggered yayınla", "do / siren + bildirim"], "#F7DCDC")

# başlangıç
c.out.append(f'<circle cx="170" cy="300" r="12" fill="{INK}"/>')
c.arrow([(170, 312), (170, 378)], "async")

# geçişler
c.arrow(
    [(240, 380), (240, 170), (638, 170)],
    "async",
    "arm_home(pin) / arm_away(pin)\n[PIN doğru ∧ exit_delay > 0]",
    250,
    128,
    15,
    lanchor="start",
)
c.arrow([(380, 445), (282, 445)], "async")
c.text(331, 500, "disarm(pin)", 15, halo=True)
c.text(331, 520, "[PIN doğru]", 15, fill=SOFT, italic=True, halo=True)
c.arrow([(700, 232), (580, 398)], "async", "tick [süre doldu ∧\nhedef = HOME]", 520, 290, 15, lanchor="end")
c.arrow([(910, 232), (1140, 398)], "async", "tick [süre doldu ∧\nhedef = AWAY]", 1050, 290, 15, lanchor="start")
# öz-geçiş
c.path("M970 150 C 1040 150, 1040 205, 972 205", marker="m-open")
c.text(1048, 170, "arm_home / arm_away", 15, anchor="start", halo=True)
c.text(1048, 190, "/ hedef değişir", 15, anchor="start", fill=SOFT, halo=True)

c.arrow([(690, 425), (1038, 425)], "async", "arm_away(pin)", 864, 417, 15)
c.arrow([(1040, 468), (692, 468)], "async", "arm_home(pin)", 864, 460, 15)
c.arrow([(555, 490), (555, 698)], "async", "sensor(kapı açıldı)", 565, 600, 15, lanchor="start")
c.arrow([(1100, 490), (712, 720)], "async", "sensor(hareket ∨ kapı)", 925, 600, 15, lanchor="start")
c.arrow([(710, 755), (998, 755)], "async", "tick [süre doldu]", 854, 747, 15)
# duman: her durumdan
c.arrow(
    [(60, 440), (30, 440), (30, 910), (1165, 910), (1165, 812)],
    "async",
    "sensor(duman) — her durumdan (TRIGGERED hariç)",
    600,
    902,
    15,
)

c.note(60, 580, 290, ["PIN 3 kez hatalıysa:", "kilitlenir, AlarmTriggered", "(warning); yönetici açar."])

p = c.save("durum-guvenlik", OUT)
if __name__ == "__main__":
    from umlkit import render_png

    render_png([p])
