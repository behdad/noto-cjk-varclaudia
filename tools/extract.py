"""Extract all glyphs' contours at both wght masters.  usage: extract.py FONT.otf OUT.pkl
OUT: dict(glyphs=[[(sig, light Nx2, bold Nx2), ...] per gid], bytes=[charstring size incl. private subrs unexpanded], cmap, subst)
sig has one letter per segment (l/c); closing lines explicit; points are cyclic (last segment ends at point 0)."""
import sys, os, pickle
from multiprocessing import Pool
import numpy as np
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import RecordingPen

def contours(rec):
    out = []; sig = pts = None
    for op, a in rec:
        if op == "moveTo": sig, pts = "", [a[0]]
        elif op == "lineTo": sig += "l"; pts += a
        elif op == "curveTo": assert len(a) == 3; sig += "c"; pts += a
        elif op == "closePath": out.append((sig, pts))
        else: raise ValueError(op)
    return out

def work(args):
    path, gids = args
    f = TTFont(path, lazy=True); go = f.getGlyphOrder(); ax = f["fvar"].axes[0]
    gs = [f.getGlyphSet(location={"wght": w}) for w in (ax.minValue, ax.maxValue)]
    out = {}
    for gid in gids:
        ms = []
        for g in gs:
            p = RecordingPen(); g[go[gid]].draw(p); ms.append(contours(p.value))
        assert [s for s, _ in ms[0]] == [s for s, _ in ms[1]], gid
        cs = []
        for (s, a), (_, b) in zip(*ms):
            a, b = np.array(a, float), np.array(b, float)
            if len(a) > 1 and (a[0] == a[-1]).all() and (b[0] == b[-1]).all(): a, b = a[:-1], b[:-1]
            else: s += "l"
            cs.append((s, a.astype("f4"), b.astype("f4")))
        out[gid] = cs
    return out

if __name__ == "__main__":
    path, dst = sys.argv[1:]
    f = TTFont(path, lazy=True); N = f["maxp"].numGlyphs; n = os.cpu_count(); R = {}
    with Pool(n) as p:
        for r in p.imap_unordered(work, [(path, range(i, N, n * 8)) for i in range(n * 8)]): R.update(r)
    ci = f["CFF2"].cff.topDictIndex[0].CharStrings.charStringsIndex
    o = ci.offsets; size = [o[i + 1] - o[i] for i in range(N)]
    rid = f.getReverseGlyphMap(); subst = []
    for i, l in enumerate(f["GSUB"].table.LookupList.Lookup):
        for st in l.SubTable:
            st = getattr(st, "ExtSubTable", st)
            if st.LookupType == 1: subst += [(i, rid[a], rid[b]) for a, b in st.mapping.items()]
            elif st.LookupType == 3: subst += [(i, rid[a], rid[b]) for a, bs in st.alternates.items() for b in bs]
    pickle.dump(dict(glyphs=[R[i] for i in range(N)], bytes=size, cmap={u: rid[g] for u, g in f.getBestCmap().items()}, subst=subst), open(dst, "wb"), 4)
    print(path, "glyphs", N, "charstring bytes", sum(size))
