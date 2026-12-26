"""Give every glyph the character it stands for.  Unencoded glyphs get it from substitutions, or from variation sequences.
usage: labels.py GLYPHS.pkl LABELS.pkl FONT.otf...   (all regional fonts; the first one that maps a glyph wins)"""
import sys, pickle
from fontTools.ttLib import TTFont
src, dst, *fonts = sys.argv[1:]; D = pickle.load(open(src, "rb")); lab = {}; varied = {}
for p in fonts:
    f = TTFont(p, lazy=True); rid = f.getReverseGlyphMap()
    for u, g in f.getBestCmap().items(): lab.setdefault(rid[g], u)
    for t in f["cmap"].tables:
        if t.format == 14:
            for v in sorted(t.uvsDict):
                for u, g in t.uvsDict[v]:
                    if g: varied.setdefault(rid[g], u)
def follow():
    more = True
    while more:
        more = False
        for _, a, c in D["subst"]:
            if a in lab and c not in lab: lab[c] = lab[a]; more = True
follow(); n = len(lab)
for g, u in varied.items(): lab.setdefault(g, u)
follow(); pickle.dump(lab, open(dst, "wb")); print("labels", len(lab), "of", len(D["glyphs"]), "-", len(lab) - n, "from variation sequences")
