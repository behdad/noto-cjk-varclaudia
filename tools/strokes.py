"""Refit the single strokes by class, after the parts have been chosen.
usage: strokes.py FAMILY GLYPHS.pkl CHOICE.pkl CLASSES.tsv OUT.pkl [tol] [kmax]

choose.py fits the single-stroke parts once per contour signature, over all contours of the font, because it needs a
price for every contour that a part could replace.  What is left outside the parts afterwards is another population:
sweeps, dots and bars of every direction and length.  One set of stroke parts per signature serves it badly: a
reference needs many axis values, often two-byte ones, and the long sweeps do not fit at all.

So the contours that are left are sorted into classes by simple geometry, with the hand-made table CLASSES.tsv, and
each class gets stroke parts of its own, fitted with the same code and the same tolerance.  The parts chosen by
choose.py stay as they are.  Signatures that the table does not list keep the stroke parts of choose.py.

A contour becomes a reference when that takes fewer bytes than its outline, and a stroke part stays when its
references save more than its own bytes.  OUT.pkl is CHOICE.pkl with other 'strokes' and 'smodels'."""
import sys, os, pickle, time, collections, numpy as np
from multiprocessing import get_context
from fit import rot, prep, fitall, finish
import build
T0 = time.time(); MIN = 12                       # a class with fewer contours gets no part
def log(*a): print("[%4.0fs]" % (time.time() - T0), *a, flush=True)
def alignone(items):
    """the contours as rows of light and bold points, all started at the same corner (as in choose.py)"""
    out = []
    for g, j in items:
        P = prep(G[g][j])[1]; b = P[:, 0] - P[0].min(0); out.append(P[np.argmin(b[:, 0] - b[:, 1])])
    return np.rint(np.array(out)).astype(np.int32).reshape(len(items), -1)
def features(X):
    """the features of the table, for rows of alignone(): all of the light master, but rect of both"""
    m, d = X.shape; n = d // 4; Q = X.reshape(m, 2, n, 2); L = Q[:, 0].astype(float); f = {}
    R = L - L.mean(1, keepdims=True); _, v = np.linalg.eigh(np.einsum("mni,mnj->mij", R, R)); u = v[:, :, 1]; u = u * np.where(u[:, 1:2] < 0, -1, 1)
    f["ang"] = np.degrees(np.arctan2(u[:, 1], u[:, 0])) % 180; a = np.einsum("mni,mi->mn", R, u); f["len"] = a.max(1) - a.min(1)
    f["w"], f["h"] = (L.max(1) - L.min(1)).T; f["t"] = np.minimum(f["w"], f["h"]); f["l"] = np.maximum(f["w"], f["h"]); f["tall"] = (f["h"] > f["w"]) * 1
    f["rect"] = ((Q - np.roll(Q, 1, 2)) == 0).any(3).all((1, 2)) * 1
    a = L - np.roll(L, 1, 1); b = np.roll(L, -1, 1) - L; right = a[:, :, 0] * b[:, :, 1] - a[:, :, 1] * b[:, :, 0] < 0
    f["turn"] = (right * (1 << np.arange(n))[None]).sum(1) if n <= 11 else np.zeros(m, int)
    return f
def classify(spec, f):
    """the class of every contour, as a name like 1.0.2.3: its bin in each feature of spec"""
    cols = []
    for part in spec.split(";"):
        name, _, b = part.partition(":"); b = [float(x) for x in b.split(",")] if b else None
        v = np.where(f["ang"] >= float(name[4:]), f["ang"] - 180, f["ang"]) if name.startswith("ang@") else f[name]
        cols.append(np.digitize(v, b) if b else v.astype(int))
    return [".".join(map(str, r)) for r in np.array(cols).T]
def outline(g, j): return len(build.charstring(*build.literal([G[g][j]])[:2], 0))
def partbytes(o):
    sigs, M, ids = build.component((o.sigs, o.c, o.Dp, o.Dn, o.P, 0), build.Regions()); return len(build.charstring(sigs, M, 1)) + 4   # with its offset
def classjob(a):
    """-> key, stroke parts, and for every contour that becomes a reference: glyph, contour, part, k, axis values, translation"""
    key, items = a; none = key, [], []
    if len(items) < MIN: return none
    X = alignone(items); alt = np.array([outline(g, j) for g, j in items], float); M = fitall([key[0]], X, alt, TOL, KMAX, 3)
    for rnd in range(3):                           # drop the parts that cost more than their references save, and code again
        if not M: return none
        C, I, Ks, As, Ts = finish(X, alt, M, TOL); mb = [partbytes(o) for o in M]
        keep = [q for q in range(len(M)) if (alt[I == q] - C[I == q]).sum() > mb[q]]
        if len(keep) == len(M): break
        M = [M[q] for q in keep]
        for o in M: o.members = None               # finish() reshapes a part only the first time
    else:
        if not M: return none
        C, I, Ks, As, Ts = finish(X, alt, M, TOL)
    return key, [(o.sigs, o.c, o.Dp, o.Dn, o.P, o.fixed) for o in M], [(g, j, int(I[i]), int(Ks[i]), list(As[i]), Ts[i].tolist()) for i, (g, j) in enumerate(items) if I[i] >= 0]

if __name__ == "__main__":
    fam, gl, src, table, dst = sys.argv[1:6]; TOL = float(sys.argv[6]) if len(sys.argv) > 6 else 2.; KMAX = int(sys.argv[7]) if len(sys.argv) > 7 else 16
    G = pickle.load(open(gl, "rb"))["glyphs"]; PL = pickle.load(open(src, "rb")); nw = int(os.environ.get("JOBS", 22)); spec = {}
    for l in open(table, encoding="utf-8"):
        r = l.rstrip("\n").split("\t")
        if not l.startswith("#") and r[0] == fam: spec[r[1]] = r[2]
    memo = {}; left = collections.defaultdict(list)
    for g, pl in PL["plan"].items():
        cov = {j for u in pl for j in u[0]}
        for j, c in enumerate(G[g]):
            if j in cov: continue
            s = memo.get(c[0]) or memo.setdefault(c[0], rot(c[0])[0])
            if s in spec: left[s].append((g, j))
    sig = lambda k: k if isinstance(k, str) else k[0]                # a stroke part belongs to a signature, or to a (signature, class) from an earlier run
    strokes = {k: v for k, v in PL["strokes"].items() if sig(v[0][0]) not in spec}; sm = {s: m for s, m in PL["smodels"].items() if sig(s) not in spec}
    was = sum(1 for s in left for i in left[s] if i in PL["strokes"]); jobs = []
    for s in sorted(left):
        items = sorted(left[s]); by = collections.defaultdict(list)
        for i, c in zip(items, classify(spec[s], features(alignone(items)))): by[c].append(i)
        jobs += [((s, c), v) for c, v in sorted(by.items())]
    log("signatures", len(left), "contours outside the parts", sum(map(len, left.values())), "references now", was, "classes", len(jobs))
    n = 0
    with get_context("fork").Pool(nw) as p:
        for key, models, refs in p.imap_unordered(classjob, sorted(jobs, key=lambda x: -len(x[1])), 1):
            if models: sm[key] = models
            for g, j, q, k, A, t in refs: strokes[g, j] = ((key, q), k, A, t); n += 1
    log("stroke parts", sum(len(m) for k, m in sm.items() if isinstance(k, tuple)), "in", sum(isinstance(k, tuple) for k in sm), "classes; references", n, "own outlines", sum(map(len, left.values())) - n)
    PL["strokes"] = strokes; PL["smodels"] = sm; pickle.dump(PL, open(dst, "wb"), 4); log("written", dst)
