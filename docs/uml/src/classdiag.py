"""Küçük bir UML sınıf diyagramı çizicisi (SVG) — slayt boyutunda, okunur yazı.

İlişkiler (UML 2):
  inherit   ───▷   kalıtım (genelleme), içi boş üçgen ebeveynde
  realize   ┄┄┄▷   arayüz gerçekleme
  compose   ◆───   bileşim (parça bütünsüz yaşamaz), dolu elmas bütünde
  aggregate ◇───   toplama, boş elmas bütünde
  assoc     ───>   yönlü ilişki (gezinilebilirlik)
  link      ────   yönsüz ilişki
  dep       ┄┄┄>   bağımlılık («kullanır», «üretir»)
"""

from __future__ import annotations

from dataclasses import dataclass, field

INK, SOFT, LINE = "#161B24", "#4A5262", "#4A5262"
HEAD_FILL, BODY_FILL = "#E2EFEC", "#FFFFFF"
ABSTRACT_FILL = "#F6ECD9"
FONT = "Inter, Arial, sans-serif"
FS, LH = 17, 23  # üye yazı boyutu ve satır yüksekliği


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


@dataclass
class Cls:
    name: str
    x: float
    y: float
    w: float
    attrs: list[str] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)
    stereo: str | None = None
    abstract: bool = False
    compact: bool = False  # yalnızca ad (ör. alt durum sınıfları)

    @property
    def head_h(self) -> float:
        return 56 if self.stereo else 38

    @property
    def h(self) -> float:
        if self.compact:
            return self.head_h
        a = max(len(self.attrs), 0) * LH + (12 if self.attrs else 8)
        m = max(len(self.methods), 0) * LH + (12 if self.methods else 8)
        return self.head_h + a + m

    def side(self, s: str, f: float = 0.5) -> tuple[float, float]:
        return {
            "T": (self.x + self.w * f, self.y),
            "B": (self.x + self.w * f, self.y + self.h),
            "L": (self.x, self.y + self.h * f),
            "R": (self.x + self.w, self.y + self.h * f),
        }[s]


class Diagram:
    def __init__(self, w: int, h: int) -> None:
        self.w, self.h = w, h
        self.classes: dict[str, Cls] = {}
        self.out: list[str] = []
        self.labels: list[str] = []

    def add(self, c: Cls) -> Cls:
        self.classes[c.name] = c
        return c

    # ------------------------------------------------------------ çizim
    def _text(self, x, y, s, size=FS, weight=400, fill=INK, anchor="start", italic=False, target=None):
        st = ' font-style="italic"' if italic else ""
        (target if target is not None else self.out).append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{st}>{esc(s)}</text>'
        )

    def _draw_class(self, c: Cls) -> None:
        fill = ABSTRACT_FILL if c.abstract or c.stereo in ("«interface»",) else HEAD_FILL
        self.out.append(
            f'<rect x="{c.x}" y="{c.y}" width="{c.w}" height="{c.h:.1f}" rx="6" fill="{BODY_FILL}" '
            f'stroke="{INK}" stroke-width="2"/>'
        )
        self.out.append(
            f'<path d="M{c.x + 1},{c.y + c.head_h} V{c.y + 7} q0,-6 6,-6 H{c.x + c.w - 7} q6,0 6,6 V{c.y + c.head_h} Z" '
            f'fill="{fill}"/>'
        )
        cx = c.x + c.w / 2
        y = c.y + 24
        if c.stereo:
            self._text(cx, y, c.stereo, 15, 400, SOFT, "middle")
            y += 21
        self._text(cx, y + 2, c.name, 19, 700, INK, "middle", italic=c.abstract)
        if c.compact:
            return
        y0 = c.y + c.head_h
        self.out.append(f'<line x1="{c.x}" y1="{y0}" x2="{c.x + c.w}" y2="{y0}" stroke="{INK}" stroke-width="1.5"/>')
        y = y0 + 4
        for a in c.attrs:
            y += LH
            self._text(c.x + 12, y - 5, a)
        y += 8 if not c.attrs else 12
        self.out.append(
            f'<line x1="{c.x}" y1="{y - 6}" x2="{c.x + c.w}" y2="{y - 6}" stroke="{INK}" stroke-width="1.5"/>'
        )
        for m in c.methods:
            y += LH
            italic = m.endswith("*")
            self._text(c.x + 12, y - 9, m.rstrip("*"), italic=italic)

    def rel(
        self,
        kind: str,
        a: str,
        a_side: str,
        b: str,
        b_side: str,
        via: list[tuple[float, float]] | None = None,
        a_f: float = 0.5,
        b_f: float = 0.5,
        a_mult: str | None = None,
        b_mult: str | None = None,
        label: str | None = None,
        label_at: tuple[float, float] | None = None,
        mult_off: tuple[tuple[float, float], tuple[float, float]] | None = None,
    ) -> None:
        """a → b. inherit/realize: a çocuk, b ebeveyn. compose/aggregate: a bütün, b parça."""
        p0 = self.classes[a].side(a_side, a_f)
        p1 = self.classes[b].side(b_side, b_f)
        pts = [p0, *(via or []), p1]
        dashed = kind in ("realize", "dep")
        d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        start = {"compose": "url(#dfill)", "aggregate": "url(#dhollow)"}.get(kind)
        end = {"inherit": "url(#tri)", "realize": "url(#tri)", "assoc": "url(#arr)", "dep": "url(#arr)"}.get(kind)
        self.out.insert(
            0,
            f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="2"'
            + (' stroke-dasharray="8 6"' if dashed else "")
            + (f' marker-start="{start}"' if start else "")
            + (f' marker-end="{end}"' if end else "")
            + "/>",
        )
        offs = mult_off or ((10, -10), (10, -10))
        if a_mult:
            self._text(p0[0] + offs[0][0], p0[1] + offs[0][1], a_mult, 17, 700, SOFT, target=self.labels)
        if b_mult:
            self._text(p1[0] + offs[1][0], p1[1] + offs[1][1], b_mult, 17, 700, SOFT, target=self.labels)
        if label and label_at:
            self._text(label_at[0], label_at[1], label, 16, 400, SOFT, "middle", italic=True, target=self.labels)

    def tree(self, parent: str, children: list[str], bus_y: float, kind: str = "inherit") -> None:
        """Ortak üçgenli kalıtım ağacı (UML'de 'paylaşılan hedef' stili)."""
        p = self.classes[parent]
        px, py = p.side("B")
        dashed = ' stroke-dasharray="8 6"' if kind == "realize" else ""
        self.out.insert(
            0,
            f'<path d="M{px:.1f},{bus_y} L{px:.1f},{py:.1f}" fill="none" stroke="{LINE}" stroke-width="2"'
            f'{dashed} marker-end="url(#tri)"/>',
        )
        xs = []
        for ch in children:
            cx, cy = self.classes[ch].side("T")
            xs.append(cx)
            self.out.insert(
                0,
                f'<path d="M{cx:.1f},{cy:.1f} L{cx:.1f},{bus_y}" fill="none" stroke="{LINE}" stroke-width="2"{dashed}/>',
            )
        xs.append(px)
        self.out.insert(
            0,
            f'<path d="M{min(xs):.1f},{bus_y} L{max(xs):.1f},{bus_y}" fill="none" stroke="{LINE}" stroke-width="2"{dashed}/>',
        )

    def note(self, x, y, w, lines: list[str]) -> None:
        h = 18 + len(lines) * 24
        self.out.append(
            f'<path d="M{x},{y} H{x + w - 16} L{x + w},{y + 16} V{y + h} H{x} Z M{x + w - 16},{y} V{y + 16} H{x + w}" '
            f'fill="#FFF8E6" stroke="{SOFT}" stroke-width="1.5"/>'
        )
        for i, t in enumerate(lines):
            self._text(x + 12, y + 30 + i * 24, t, 16, 400, SOFT)

    def svg(self) -> str:
        for c in self.classes.values():
            self._draw_class(c)
        defs = (
            "<defs>"
            f'<marker id="tri" viewBox="0 0 20 20" refX="19" refY="10" markerWidth="20" markerHeight="20" '
            f'markerUnits="userSpaceOnUse" orient="auto"><path d="M1,1 L19,10 L1,19 Z" fill="#FFFFFF" stroke="{LINE}" stroke-width="2"/></marker>'
            f'<marker id="arr" viewBox="0 0 16 16" refX="15" refY="8" markerWidth="16" markerHeight="16" '
            f'markerUnits="userSpaceOnUse" orient="auto"><path d="M1,1 L15,8 L1,15" fill="none" stroke="{LINE}" stroke-width="2"/></marker>'
            f'<marker id="dfill" viewBox="0 0 26 14" refX="1" refY="7" markerWidth="26" markerHeight="14" '
            f'markerUnits="userSpaceOnUse" orient="auto"><path d="M1,7 L13,1 L25,7 L13,13 Z" fill="{INK}" stroke="{INK}" stroke-width="1.5"/></marker>'
            f'<marker id="dhollow" viewBox="0 0 26 14" refX="1" refY="7" markerWidth="26" markerHeight="14" '
            f'markerUnits="userSpaceOnUse" orient="auto"><path d="M1,7 L13,1 L25,7 L13,13 Z" fill="#FFFFFF" stroke="{INK}" stroke-width="1.5"/></marker>'
            "</defs>"
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}">'
            f'<rect width="{self.w}" height="{self.h}" fill="#F4F1EA"/>{defs}'
            + "".join(self.out)
            + "".join(self.labels)
            + "</svg>"
        )
