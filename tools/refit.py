"""Fit every part again, to references that name only the axes they need.

The uses of a part are split in two as long as that saves bytes.  Each group gets a new part, trained from several starts, and the best selection of the
new parts and the old one stays.  Uses that no part can draw, or that cost more than their contours do alone, are released.
usage: refit.py GLYPHS.pkl CHOICE.pkl STROKES.pkl OUT.pkl [SHARD SHARDS]     JOBS: number of processes
OUT: parts {key: part}, uses {key: ([(glyph, contours)], outlines, what each costs without a part)}, fixed {key: (part, uses, translations)} for parts
without axes, loose [(glyph, contour)]"""
import os, pickle, sys, time, collections, numpy as np
import build
from fit import prep, refbytes
from parts import *
from multiprocessing import get_context

def references(G, PL):
    """part -> [(glyph, contours, number of axes, values, translation)]"""
    out = collections.defaultdict(list)
    for g, pl in PL["plan"].items():
        cov = set()
        for js, k, *r in pl: cov |= set(js); out[k].append((g, tuple(js), *r))
        for j in range(len(G[g])):
            if j not in cov and (g, j) in PL["strokes"]: k, *r = PL["strokes"][g, j]; out[k].append((g, (j,), *r))
    return out
def model(k): return dict(zip(("sigs", "c", "Dp", "Dn", "P"), (PL["models"][k][1:] if isinstance(k, int) else PL["smodels"][k[0]][k[1]])[:5]))
def outlines(o, us):
    """the original outlines behind the references, point by point as in the part"""
    K = len(o["P"]); n = len(us); A = np.zeros((n, K), int); Q = np.repeat(np.asarray(o["c"], float)[None], n, 0)
    for i, u in enumerate(us): A[i, :u[2]] = u[3][:u[2]]
    if K: Z = A / np.array(o["P"], float); Q += np.maximum(Z, 0) @ np.asarray(o["Dp"], float) + np.maximum(-Z, 0) @ np.asarray(o["Dn"], float)
    Q = Q.reshape(n, 2, -1, 2) + np.array([u[4] for u in us], float).reshape(n, 1, 1, 2); X = np.empty(Q.shape, np.int32)
    for i, u in enumerate(us):
        p = 0
        for j in u[1]: S = prep(G[u[0]][j])[1]; w = S.shape[1] // 2; L = np.stack([S[:, :w], S[:, w:]], 1); X[i, :, p:p + w] = np.rint(L[np.abs(L - Q[i, :, p:p + w]).max((1, 2, 3)).argmin()]); p += w
    return X.reshape(n, -1)
def without(g, j, stroke):
    """bytes of a contour as an outline of its own, or, where it is now in a part of several, also as a single stroke"""
    v = alone(G[g][j])
    for st in () if stroke else (PL["strokes"], CH["strokes"]):
        s = st.get((g, j)); v = min(v, .95 * refbytes(s[2][:s[1]], s[3])) if s else v
    return v
def select(M, X, alt):
    """the best selection of the parts M -> (bytes, parts, part of each use or -1)"""
    C = np.array([cost(o, X, 2)[2] for o in M]).T; pb = np.array([partbytes(o) for o in M], float); on = keep(C, alt, pb)
    if not on: return float(alt.sum()), [], np.full(len(X), -1)
    C = C[:, on]; I = C.argmin(1); c = C.min(1); I[c >= alt] = -1; return float(np.minimum(c, alt).sum() + pb[on].sum()), [M[q] for q in on], I
def job(k):
    t = time.time(); us = REF[k]; old = model(k); X = outlines(old, us); m = len(X); s = old["sigs"]; stroke = not isinstance(k, int); who = [(u[0], u[1]) for u in us]
    if not len(old["P"]): return k, None, old, X, who, 0, 0
    old = rescale(old); now = cost(old, X)[2]; b = np.array([refbytes(u[3][:u[2]], u[4]) for u in us]); now = np.where(now < 1e5, now, b); was = now.sum() + partbytes(old)
    alt = np.maximum([sum(without(g, j, stroke) for j in js) for g, js in who], now).astype(np.float32); al = np.minimum(alt, now + 6).astype(np.float32)          # near the present price, so that the training doesn't give up too many uses
    M = [fit(s, X[i], al[i], R=R) for i, R in leaves(s, X, al, (3 if m > 4000 else 2) if stroke else (2 if m > 1200 else 1), np.arange(m), old)[1]]; return k, select([r[1] for r in M if r and len(r[1]["P"])] + [old], X, alt), alt, X, who, was, time.time() - t
if __name__ == "__main__":
    src, choice, strokes, dst = sys.argv[1:5]; sh, ns = map(int, sys.argv[5:7] or (0, 1)); t0 = time.time(); G = pickle.load(open(src, "rb"))["glyphs"]; CH = pickle.load(open(choice, "rb")); PL = pickle.load(open(strokes, "rb")); REF = references(G, PL)
    keys = sorted(REF, key=lambda k: (-len(REF[k]), str(k)))[sh::ns]; P = {}; U = {}; fixed = {}; loose = []; S = {}; cpu = 0.; done = 0
    def show(): print(f"{done} of {len(keys)} parts,", "; ".join(f"{q}: {n} uses, {a:.0f} -> {b:.0f} bytes ({b / a - 1:+.2%}), {c} -> {d} parts, {e} released" for q, (n, a, b, c, d, e) in S.items()), f"{time.time() - t0:.0f} s, {cpu:.0f} s of work", flush=True)
    with get_context("fork").Pool(int(os.environ.get("JOBS", 22))) as p:
        for k, r, alt, X, who, was, t in p.imap(job, keys):
            done += 1; cpu += t
            if r is None: fixed[k, 0] = alt, who, np.array([u[4] for u in REF[k]], int); continue          # `alt` is the part itself here
            v, M, I = r; free = np.flatnonzero(I < 0); loose += [(who[i][0], j) for i in free for j in who[i][1]]; z = S.setdefault("strokes" if not isinstance(k, int) else "parts of several contours", [0] * 6)
            for q, x in enumerate((len(X), was, v, 1, len(M), len(free))): z[q] += x
            for q, o in enumerate(M): i = np.flatnonzero(I == q); P[k, q] = o; U[k, q] = [who[a] for a in i], X[i], alt[i]
            if done % 200 == 0: show()
    show(); pickle.dump(dict(parts=P, uses=U, fixed=fixed, loose=loose), open(dst, "wb"), 4)
