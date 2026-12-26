"""Check a TTF's GLYF headers: the bounds must be those of all points of the default master, control points included,
and the side bearings must follow from them.  usage: bounds.py FONT.ttf"""
import sys
from fontTools.ttLib import TTFont
f = TTFont(sys.argv[1], lazy=True); t = f["GLYF"]; hm, vm = f["HMTX"].metrics, f["VMTX"].metrics; vo = f["VORG"]; bad = n = 0
for g in f.getGlyphOrder():
    x = t[g] if g in t.glyphs else None; box = (0, 0, 0, 0)      # LOCA may end after the last outline
    if x and x.numberOfContours: n += 1; head = x.xMin, x.yMin, x.xMax, x.yMax; c = x.coordinates; X, Y = [p[0] for p in c], [p[1] for p in c]; box = min(X), min(Y), max(X), max(Y); bad += head != box
    bad += hm[g][1] != box[0] or vm[g][1] != vo.VOriginRecords.get(g, vo.defaultVertOriginY) - box[3]
print(sys.argv[1], len(f.getGlyphOrder()), "glyphs,", n, "with outlines, wrong bounds or side bearings:", bad); sys.exit(bad > 0)
