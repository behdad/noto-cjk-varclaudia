"""Give every glyph the character it stands for, following substitutions for unencoded glyphs.
usage: labels.py GLYPHS.pkl LABELS.pkl FONT.otf...   (all regional fonts; the first one that maps a glyph wins)"""
import sys, pickle
from fontTools.ttLib import TTFont
src, dst, *fonts = sys.argv[1:]; D = pickle.load(open(src, "rb")); lab = {}
for p in fonts:
    f = TTFont(p, lazy=True); rid = f.getReverseGlyphMap()
    for u, g in f.getBestCmap().items(): lab.setdefault(rid[g], u)
more = True
while more:
    more = False
    for _, a, c in D["subst"]:
        if a in lab and c not in lab: lab[c] = lab[a]; more = True
pickle.dump(lab, open(dst, "wb")); print("labels", len(lab), "of", len(D["glyphs"]))
