"""Contact sheet of glyphs with contours numbered in drawing order and start points dotted."""
import subprocess
COL = ["#d62728","#1f77b4","#2ca02c","#ff7f0e","#9467bd","#8c564b","#e377c2","#7f7f7f","#bcbd22","#17becf"]
def path(sig, p):
    d = "M%g %g" % tuple(p[0]); i = 1; n = len(p)
    for s in sig:
        k = 1 if s == "l" else 3
        d += ("L" if k == 1 else "C") + " ".join("%g %g" % tuple(p[(i + j) % n]) for j in range(k)); i += k
    return d + "Z"
def sheet(cells, out, cols=8, size=190, master=1, labels=None):
    """cells: [(label, contours, [color index or None per contour])]"""
    rows = -(-len(cells) // cols); W, H = cols * size, rows * (size + 18)
    o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d"><rect width="100%%" height="100%%" fill="white"/>' % (W, H)]
    k = size / 1100
    for n, (label, cs, colors) in enumerate(cells):
        x, y = n % cols * size, n // cols * (size + 18)
        o.append('<text x="%g" y="%g" font-size="12" font-family="Noto Sans CJK JP,sans-serif">%s</text>' % (x + 4, y + 13, label))
        X, Y = x + 5, y + 18 + 900 * k
        for i, c in enumerate(cs):
            col = "#cccccc" if colors[i] is None else COL[colors[i] % 10]
            o.append('<path transform="translate(%g %g) scale(%g %g)" d="%s" fill="%s" fill-opacity=".45" stroke="%s" stroke-width="6"/>' % (X, Y, k, -k, path(c[0], c[master]), col, col))
        for i, c in enumerate(cs):
            if colors[i] is None: continue
            p = c[master]; sx, sy = p[0]; mx, my = (p.min(0) + p.max(0)) / 2
            o.append('<circle cx="%g" cy="%g" r="2.2" fill="black"/>' % (X + sx * k, Y - sy * k))
            o.append('<text x="%g" y="%g" font-size="12" font-weight="bold" text-anchor="middle" font-family="sans-serif">%d</text>' % (X + mx * k, Y - my * k + 4, i if labels is None else colors[i]))
    subprocess.run(["rsvg-convert", "-o", out], input="\n".join(o + ["</svg>"]).encode(), check=True)
