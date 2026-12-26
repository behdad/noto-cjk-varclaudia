"""Draw the bar charts of the README from its tables, for light and dark pages.  usage: charts.py README.md OUTDIR"""
import re, sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(); out = Path(sys.argv[2]); num = lambda s: float(s.replace(",", "")); cells = lambda l: [c.strip() for c in l.strip().strip("|").split("|")]
THEMES = {"": dict(ink="#191919", soft="#666666", grid="#e7e7e7", page="#ffffff", base="#c2c2c2", old="#949494", new="#257de0"), "-dark": dict(ink="#efefef", soft="#9c9c9c", grid="#30363d", page="#0d1117", base="#565c64", old="#7d828a", new="#338ced")}

def size():
    """file sizes in MB: a panel for the fonts as they are, and one for WOFF2"""
    rows = [(m[1], m[2], cells(l)) for l in text.splitlines() if (m := re.match(r"\| Noto (Sans|Serif) CJK JP, (OTF|TTF) \|", l))]; assert len(rows) == 4
    return "File size in MB", "Percentages: size compared with the original", "MB", [(title, [(f, [(x, num(c[a]) / 1e6, num(c[a + 1]) / 1e6, f"{100 * num(c[a + 1]) / num(c[a]):.0f}%") for g, x, c in rows if g == f]) for f in ("Sans", "Serif")]) for title, a in (("Uncompressed", 1), ("WOFF2", 4))]
def speed():
    """milliseconds to draw all glyphs: a panel for each format"""
    rows = []; family = None
    for l in text.splitlines():
        if re.match(r"\| *(Sans|Serif)? *\| (skrifa|HarfBuzz|FreeType) \|", l): c = cells(l); family = c[0] or family; rows.append((family, c))
    assert len(rows) == 6
    return "Time to draw all glyphs, in milliseconds", "Multiples: time compared with the original", "ms", [(title, [(f, [(c[1], num(c[a]), num(c[a + 1]), c[a + 2]) for g, c in rows if g == f]) for f in ("Sans", "Serif")]) for title, a in (("OTF", 2), ("TTF", 5))]

def draw(title, note, unit, panels, C):
    W, H, L, R, T, B, GAP, BAR = 880, 344, 50, 6, 92, 48, 36, 24; w = (W - L - R - GAP) / 2; h = H - T - B; top = max(max(b[1:3]) for _, fs in panels for _, bs in fs for b in bs); step = next(s for s in (5, 10, 20, 50, 100, 200, 500, 1000) if top / s <= 5); end = -(-top // step) * step; y = lambda v: T + h * (1 - v / end)
    s = []; t = lambda x, y, v, fill, size=12, anchor="middle", weight=400, more="": s.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="{fill}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}"{more}>{v}</text>')
    def bar(x, v, fill): a = y(v); r = min(4, y(0) - a); s.append(f'<path d="M{x:.1f} {y(0):.1f}V{a + r:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}h{BAR - 2 * r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}V{y(0):.1f}z" fill="{fill}"/>')
    t(0, 16, title, C["ink"], 15, "start", 600); t(0, 36, note, C["soft"], 12, "start")
    for x, name, c in ((W - 214, "Original", "old"), (W - 118, "VARClaudia", "new")): s.append(f'<rect x="{x}" y="6" width="12" height="12" rx="3" fill="{C[c]}"/>'); t(x + 18, 16, name, C["ink"], 13, "start")
    for p, (name, fams) in enumerate(panels):
        x0 = L + p * (w + GAP); t(x0, 70, name, C["ink"], 13, "start", 600)
        for k in range(int(end / step) + 1):
            v = k * step; s.append(f'<line x1="{x0:.1f}" x2="{x0 + w:.1f}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{C["grid"] if k else C["base"]}"/>')
            if not p: t(x0 - 8, y(v) + 4, f"{v:,.0f}", C["soft"], 12, "end")
        n = sum(len(b) for _, b in fams); slot = (w - 24) / (n + .5); x = x0 + 12          # half a slot between the families
        for f, bars in fams:
            t(x + slot * len(bars) / 2, H - 6, f, C["ink"], 13, "middle", 600)
            for name, old, new, ratio in bars: m = x + slot / 2; bar(m - BAR - 1, old, C["old"]); bar(m + 1, new, C["new"]); over = old > new; t(m + (3 if over else 1 + BAR / 2), y(new) - 6, ratio, C["ink"], 12, "start" if over else "middle", 600, f' paint-order="stroke" stroke="{C["page"]}" stroke-width="4" stroke-linejoin="round"'); t(m, H - B + 18, name, C["soft"]); x += slot
            x += slot / 2
    said = "; ".join(f"{name}: " + ", ".join(f"{f} {b[0]} {b[1]:,.0f} to {b[2]:,.0f} {unit}" for f, bs in fams for b in bs) for name, fams in panels)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" font-family="system-ui, -apple-system, \'Segoe UI\', Helvetica, Arial, sans-serif"><title>{title}, original and VARClaudia</title><desc>{said}</desc>{"".join(s)}</svg>\n'
for name, data in (("size", size()), ("speed", speed())):
    for suffix, C in THEMES.items(): (out / f"{name}{suffix}.svg").write_text(draw(*data, C))
