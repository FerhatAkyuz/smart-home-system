"""UML diyagramları için küçük SVG yardımcıları (sıralama, durum, aktivite,
bileşen, dağıtım, paket). Her betik bir ``Canvas`` kurar, öğeleri çizer ve
``save`` ile SVG + PNG üretir.

Oklar (UML 2):
  sync   ───▶  eşzamanlı mesaj (dolu üçgen uç)
  async  ───>  eşzamansız mesaj / geçiş / akış (açık uç)
  reply  ┄┄┄>  dönüş mesajı (kesikli, açık uç)
  dep    ┄┄┄>  bağımlılık («use», «import»)
  real   ┄┄┄▷  gerçekleme (içi boş üçgen)
"""

from __future__ import annotations

import pathlib

INK, SOFT, LINE = "#161B24", "#4A5262", "#4A5262"
TEAL, TEAL_FILL = "#1E6E65", "#E2EFEC"
AMBER, AMBER_FILL = "#9A5B00", "#F6ECD9"
GRAY_FILL = "#F3F4F6"
FONT = "Inter, Arial, sans-serif"


def esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Canvas:
    def __init__(self, w: int, h: int) -> None:
        self.w, self.h = w, h
        self.out: list[str] = []

    # ---- temel ----
    def text(self, x, y, s, size=17, weight=400, fill=INK, anchor="middle", italic=False, mono=False, halo=False):
        fam = "JetBrains Mono, monospace" if mono else FONT
        st = ' font-style="italic"' if italic else ""
        if halo:
            st += ' stroke="#ffffff" stroke-width="5" stroke-linejoin="round" paint-order="stroke"'
        self.out.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{st}>{esc(s)}</text>'
        )

    def lines(self, x, y, rows, size=17, lh=None, **kw):
        lh = lh or size * 1.3
        for i, r in enumerate(rows):
            self.text(x, y + i * lh, r, size, **kw)

    def rect(self, x, y, w, h, fill="#fff", stroke=INK, sw=2, rx=0, dash=False):
        d = ' stroke-dasharray="8 6"' if dash else ""
        self.out.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{sw}"{d}/>'
        )

    def line(self, x1, y1, x2, y2, stroke=LINE, sw=2, dash=False):
        d = ' stroke-dasharray="8 6"' if dash else ""
        self.out.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw}"{d}/>'
        )

    def path(self, d, stroke=LINE, sw=2, fill="none", dash=False, marker=None):
        da = ' stroke-dasharray="8 6"' if dash else ""
        m = f' marker-end="url(#{marker})"' if marker else ""
        self.out.append(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{da}{m}/>')

    def arrow(
        self, pts, kind="async", label=None, lx=None, ly=None, lsize=16, lanchor="middle", lfill=INK, italic=False
    ):
        """pts: [(x,y),...] çoklu kırık çizgi; uç son noktada."""
        dash = kind in ("reply", "dep", "real")
        marker = {"sync": "m-sync", "async": "m-open", "reply": "m-open", "dep": "m-open", "real": "m-tri"}[kind]
        d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        self.path(d, dash=dash, marker=marker)
        if label:
            if lx is None:
                (x1, y1), (x2, y2) = pts[0], pts[1]
                lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 8
            for i, row in enumerate(label.split("\n")):
                self.text(lx, ly + i * (lsize * 1.25), row, lsize, anchor=lanchor, fill=lfill, italic=italic, halo=True)

    def note(self, x, y, w, rows, size=15):
        h = len(rows) * size * 1.35 + 18
        f = 14
        self.out.append(
            f'<path d="M{x} {y} L{x + w - f} {y} L{x + w} {y + f} L{x + w} {y + h} L{x} {y + h} Z" '
            f'fill="#FFF8E6" stroke="{SOFT}" stroke-width="1.5"/>'
            f'<path d="M{x + w - f} {y} L{x + w - f} {y + f} L{x + w} {y + f}" fill="none" stroke="{SOFT}" stroke-width="1.5"/>'
        )
        self.lines(x + 10, y + 8 + size, rows, size, anchor="start", fill=SOFT)
        return h

    # ---- ortak şekiller ----
    def frame(self, x, y, w, h, kind, guard=None, sections=()):
        """UML birleşik parça (alt/opt/loop/sd). sections: ek bölme y'leri ve koşulları."""
        self.rect(x, y, w, h, fill="none", stroke=SOFT, sw=1.6)
        tw = max(44, len(kind) * 10 + 18)
        self.out.append(
            f'<path d="M{x} {y} L{x + tw} {y} L{x + tw} {y + 18} L{x + tw - 10} {y + 28} L{x} {y + 28} Z" '
            f'fill="{GRAY_FILL}" stroke="{SOFT}" stroke-width="1.6"/>'
        )
        self.text(x + 8, y + 20, kind, 15, 700, anchor="start")
        if guard:
            self.text(x + tw + 10, y + 20, guard, 15, anchor="start", fill=SOFT, italic=True, halo=True)
        for sy, sg in sections:
            self.line(x, sy, x + w, sy, stroke=SOFT, sw=1.4, dash=True)
            if sg:
                self.text(x + 10, sy + 20, sg, 15, anchor="start", fill=SOFT, italic=True, halo=True)

    def save(self, name: str, outdir: pathlib.Path) -> pathlib.Path:
        defs = f"""<defs>
<marker id="m-sync" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="12" markerHeight="12" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L12 6 L0 12 Z" fill="{LINE}"/></marker>
<marker id="m-open" viewBox="0 0 14 14" refX="13" refY="7" markerWidth="14" markerHeight="14" orient="auto" markerUnits="userSpaceOnUse"><path d="M1 1 L13 7 L1 13" fill="none" stroke="{LINE}" stroke-width="2"/></marker>
<marker id="m-tri" viewBox="0 0 18 18" refX="17" refY="9" markerWidth="18" markerHeight="18" orient="auto" markerUnits="userSpaceOnUse"><path d="M1 1 L17 9 L1 17 Z" fill="#fff" stroke="{LINE}" stroke-width="2"/></marker>
</defs>"""
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}"><rect width="100%" height="100%" fill="#ffffff"/>{defs}'
            + "".join(self.out)
            + "</svg>"
        )
        outdir.mkdir(parents=True, exist_ok=True)
        p = outdir / f"{name}.svg"
        p.write_text(svg, encoding="utf-8")
        return p


def render_png(svgs: list[pathlib.Path], scale: int = 2) -> None:
    """SVG'leri Chromium ile PNG'ye çevirir (playwright gerekir)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for s in svgs:
            txt = s.read_text(encoding="utf-8")
            import re

            w, h = map(int, re.search(r'width="(\d+)" height="(\d+)"', txt).groups())
            pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)
            pg.set_content(f"<html><body style='margin:0'>{txt}</body></html>")
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(s.with_suffix(".png")), clip={"x": 0, "y": 0, "width": w, "height": h})
            pg.close()
        b.close()
