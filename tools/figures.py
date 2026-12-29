"""Draw the pictures of parts for the README from the finished fonts, for light and dark pages.  usage: figures.py FONTDIR OUTDIR
parts: a kanji taken apart.  reuse: one part in several kanji."""
import sys
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib.models import normalizeLocation
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
PARTS = {"Sans": "江", "Serif": "好"}; REUSE = {"Sans": "見算顔頭想買員", "Serif": "月門前角姉用期"}          # those of a row in REUSE must have a part in common
THEMES = {"": dict(ink="#191919", soft="#666666", grid="#e7e7e7", rest="#c2c2c2", hues=["#257de0", "#e0662a", "#1c9a5b", "#8a56d8", "#d63a78", "#b58a00"]),
          "-dark": dict(ink="#efefef", soft="#9c9c9c", grid="#30363d", rest="#565c64", hues=["#338ced", "#f0804a", "#35b877", "#a57af0", "#ec5f96", "#d0a520"])}
W, L, T, GAP = 880, 52, 50, 12

class Font:
    def __init__(self, path):
        self.f = f = TTFont(path, lazy=True); v = f["VARC"].table; self.at = {g: i for i, g in enumerate(v.Coverage.glyphs)}; self.refs = v.VarCompositeGlyphs.VarCompositeGlyph; self.lists = v.AxisIndicesList.Item; self.cmap = f.getBestCmap()
        self.axes = [a.axisTag for a in f["fvar"].axes]; self.wght = normalizeLocation({"wght": 400}, {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in f["fvar"].axes})["wght"]
        if "avar" in f: self.wght = f["avar"].renormalizeLocation({"wght": self.wght}, f, dropZeroes=False)["wght"]
    def parts(self, glyph, x=0, y=0):
        """(part, axis values, x, y) for each reference, also of those in groups"""
        for c in self.refs[self.at[glyph]].components:          # read only when needed
            t = c.transform; at = x + t.translateX, y + t.translateY
            if c.glyphName in self.at: assert c.glyphName != glyph, "has an outline of its own"; yield from self.parts(c.glyphName, *at)
            else: yield c.glyphName, {self.axes[i]: a for i, a in zip(self.lists[c.axisIndicesIndex], c.axisValues)} if c.axisIndicesIndex is not None else {}, *at
    def of(self, char): return list(self.parts(self.cmap[ord(char)]))
    def draw(self, pen, part, axes): g = self.f.getGlyphSet(location={"wght": self.wght, **axes}, normalized=True); g[part].draw(pen)
    def path(self, part, axes, x, y, k, left, base, fill):
        pen = SVGPathPen(None, lambda v: f"{v:.1f}".removesuffix(".0")); self.draw(TransformPen(pen, (k, 0, 0, -k, left + x * k, base - y * k)), part, axes); return f'<path fill="{fill}" d="{pen.getCommands()}"/>'
    def middle(self, part): b = BoundsPen(None); self.draw(b, part, {}); x0, y0, x1, y1 = b.bounds; return (x0 + x1) / 2, (y0 + y1) / 2

def parts(font, char, C, k, cell, base, last):
    """each part as it is stored and as the kanji uses it, and then all of them"""
    refs = font.of(char); hues = C["hues"][:len(refs)]; assert len(hues) == len(refs), "more parts than colours"; s = [f'<rect x="{cell(i) + .5:.1f}" y="{base - 880 * k + .5:.1f}" width="{1000 * k - 1:.1f}" height="{1000 * k - 1:.1f}" rx="4" fill="none" stroke="{C["grid"]}"/>' for i in (*range(len(refs)), last)]
    for i, ((p, a, x, y), hue) in enumerate(zip(refs, hues)): s += [font.path(p, {}, x, y, k, cell(i), base, C["rest"]), font.path(p, a, x, y, k, cell(i), base, hue)]
    return s + [font.path(*r, k, cell(last), base, hue) for r, hue in zip(refs, hues)]
def reuse(font, chars, C, k, cell, base, last):
    """the part as it is stored, and then the kanji that use it"""
    refs = [font.of(c) for c in chars]; both = set.intersection(*({r[0] for r in rs} for rs in refs)); assert both, f"no part is in all of {chars}"; part = min(both); x, y = font.middle(part)
    s = [font.path(part, {}, 500 - x, 380 - y, k, cell(0), base, C["hues"][0])]
    for i, rs in enumerate(refs): s += [font.path(*r, k, cell(i + 1), base, C["hues"][0] if r[0] == part else C["rest"]) for r in sorted(rs, key=lambda r: r[0] == part)]
    return s
def figure(fonts, rows, draw, title, note, n, C):
    size = (W - L - GAP * (n - 1)) / n; H = T + 2 * size + GAP; s = []; t = lambda x, y, v, fill, size, weight=400: s.append(f'<text x="{x}" y="{y:.0f}" fill="{fill}" font-size="{size}" font-weight="{weight}">{v}</text>')
    t(0, 16, title, C["ink"], 15, 600); t(0, 36, note, C["soft"], 12)
    for i, (f, chars) in enumerate(rows.items()): top = T + i * (size + GAP); t(0, top + size / 2 + 4, f, C["ink"], 13, 600); s += draw(fonts[f], chars, C, size / 1000, lambda j: L + j * (size + GAP), top + .88 * size, n - 1)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}" width="{W}" height="{H:.0f}" role="img" font-family="system-ui, -apple-system, \'Segoe UI\', Helvetica, Arial, sans-serif"><title>{title}</title><desc>{note}</desc>{"".join(s)}</svg>\n'

if __name__ == "__main__":
    fonts = {f: Font(Path(sys.argv[1]) / f"Noto{f}CJKjp-VARClaudia-VF.otf") for f in PARTS}; out = Path(sys.argv[2])
    for suffix, C in THEMES.items():
        (out / f"parts{suffix}.svg").write_text(figure(fonts, PARTS, parts, "The parts of a kanji", "Grey: the part as it is stored. Colour: the part as this kanji adjusts it. Right: all of them together.", 1 + max(len(fonts[f].of(c)) for f, c in PARTS.items()), C))
        (out / f"reuse{suffix}.svg").write_text(figure(fonts, REUSE, reuse, "One part in several kanji", "Left: the part as it is stored. Right of it: kanji that use it.", 1 + max(map(len, REUSE.values())), C))
