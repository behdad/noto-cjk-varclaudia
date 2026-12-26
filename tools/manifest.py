"""Describe the staged release files.  usage: manifest.py DIST > DIST/verified.json"""
import sys, json, hashlib
from pathlib import Path
from fontTools.ttLib import TTFont
d = Path(sys.argv[1]); here = Path(__file__).resolve().parent.parent; out = []; sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
for fam in ("Sans", "Serif"):
    for ext in ("ttf", "otf"):                      # the demo shows the first one
        p = d / f"Noto{fam}CJKjp-VARClaudia-VF.{ext}"; w = Path(f"{p}.woff2"); o = here / f"noto-cjk/{fam}/Variable/{ext.upper()}/Noto{fam}CJKjp-VF.{ext}"; f = TTFont(p, lazy=True); ax = f["fvar"].axes[0]
        out.append(dict(name=f"Noto {fam} CJK JP VARClaudia {ext.upper()}", file=p.name, bytes=p.stat().st_size, sha256=sha(p), woff2=w.name, woff2_bytes=w.stat().st_size, woff2_sha256=sha(w), original_bytes=o.stat().st_size,
            weights=[int(ax.minValue), int(ax.maxValue)], glyphs=len(f.getGlyphOrder()), codepoints=len(f.getBestCmap()), max_error=2))
json.dump(out, sys.stdout, indent=2); print()
