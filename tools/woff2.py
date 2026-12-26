"""Compress fonts to WOFF2 at maximum quality and report sizes; the lower-case glyf table is stored transformed.  usage: woff2.py OUTDIR FONT.otf..."""
import sys, os, time
from multiprocessing import Pool
from fontTools.ttLib import TTFont
def pack(a):
    src, out = a; t = time.time(); f = TTFont(src, lazy=True, recalcBBoxes=False, recalcTimestamp=False); f.flavor = "woff2"; dst = os.path.join(out, os.path.basename(src) + ".woff2"); f.save(dst, reorderTables=False)
    g, h = TTFont(src, lazy=True), TTFont(dst, lazy=True); same = [t for t in g.reader.keys() if t not in ("head", "DSIG", "glyf", "loca") and g.reader[t] != h.reader[t]]
    return "%s %d -> %d bytes, %.1f%%, %.0f s%s" % (os.path.basename(src), os.path.getsize(src), os.path.getsize(dst), 100 * os.path.getsize(dst) / os.path.getsize(src), time.time() - t, ", TABLES DIFFER: %s" % same if same else "")
if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    with Pool(int(os.environ.get("JOBS", 6))) as p:
        for r in p.imap(pack, [(s, sys.argv[1]) for s in sys.argv[2:]]): print(r, flush=True)
