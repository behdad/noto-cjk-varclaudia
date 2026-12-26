"""Share the outlines that are left over: whole glyphs that no part draws, and what remains of kanji next to their parts.

Contours that follow each other in one glyph and occur again elsewhere, moved or a little different, become parts as well.  Where one shape is within
2 units of all of them, the part has no axes; where many have the same structure, parts with axes are trained for them, too.  Single contours may also
be drawn by the parts for strokes.  Each glyph takes its cheapest cover, and each part has to pay for itself, including its glyph ID.
usage: share.py ORIGINAL.otf GLYPHS.pkl PLAN.pkl OUT.pkl [all]     JOBS: number of processes
Kana, Latin letters and common punctuation stay as they are unless `all` is given: they would take two to three times as long to draw."""
import os, sys, time, pickle, collections, functools, numpy as np
from multiprocessing import get_context
from fontTools.ttLib import TTFont
import build, charstring
from fit import rot, refbytes
from parts import *
TOL = 2; RUN = 16          # units; contours in a run at most
ID = 6.                    # what a glyph ID below 65,536 is worth in bytes, because a group of parts could have it
KEEP = (0x20, 0x24F), (0x300, 0x36F), (0x1E00, 0x1EFF), (0x2000, 0x206F), (0x3000, 0x30FF), (0x31F0, 0x31FF), (0xFF00, 0xFF9F), (0xFFE0, 0xFFEE)
def log(*a): print(f"[{time.time() - T0:4.0f} s]", *a, flush=True)
JOBS = int(os.environ.get("JOBS", 22))
def pool(): return get_context("fork").Pool(JOBS)

def text(f):
    """glyphs of kana, Latin letters and common punctuation, with the variants that features for writing mode and width have for them"""
    at = {n: g for g, n in enumerate(f.getGlyphOrder())}; out = {at[n] for c, n in f.getBestCmap().items() if any(a <= c <= b for a, b in KEEP)}; t = f["GSUB"].table
    use = {i for r in t.FeatureList.FeatureRecord if r.FeatureTag in ("vert", "vrt2", "hkna", "vkna", "ruby", "hwid", "fwid", "pwid", "locl", "ccmp", "liga", "zero", "ital") for i in r.Feature.LookupListIndex}; more = True
    while more:
        n = len(out)
        for i in use:
            for s in t.LookupList.Lookup[i].SubTable: s = getattr(s, "ExtSubTable", s); out.update(at[b] for a, b in getattr(s, "mapping", {}).items() if at[a] in out)
        more = len(out) > n
    return out
def contour(c):
    """a contour from its highest possible start -> signature, light and bold points"""
    s, offs = rot(c[0]); P = np.stack([c[1], c[2]]).round().astype(np.int32); k = max(offs, key=lambda o: (P[0, o, 1] - .3 * P[0, o, 0], -o)); return s, np.roll(P, -k, 1)
def rows(k): return np.concatenate([np.stack([C[i][a + q][1] for i, a in RUNS[k]]) for q in range(len(k))], 2)          # (runs, 2, points, 2)
def value(k): return np.array([sum(LIT[i][a:a + len(k)]) for i, a in RUNS[k]], float)
def fixed(k, c): n = len(c) // 4; c = np.asarray(c).reshape(2, n, 2); return build.size(*charstring.starts(list(k), np.stack([c[0], c[1] - c[0]]))) + 9 + ID

def middle(lo, hi):
    """one of the whole numbers that lie in most of the intervals"""
    x = np.unique(np.concatenate([lo, hi])); n = ((lo[:, None] <= x) & (x <= hi[:, None])).sum(0); return int(x[np.lexsort((np.abs(x), -n))[0]])
def still(k):
    """parts without axes: shapes that lie within the limit of as many runs as possible -> [(part, [(run, translation)])]"""
    X = rows(k).astype(np.int32).reshape(len(RUNS[k]), -1, 2); m = len(X); Y = X - X[:, :1]; U, inv = np.unique(Y.reshape(m, -1), axis=0, return_inverse=True); inv = inv.ravel(); W = U.reshape(len(U), -1, 2); V = W.transpose(1, 2, 0).astype(np.int16)
    v = value(k); g = np.bincount(inv, v - 7); ids = np.argsort(-g)[:500]; left = np.ones(len(U), bool); out = []; least = .6 * (v[0] + 10)
    def serves(c): R = V - np.asarray(c, np.int16)[:, :, None]; return ((R.max(0) - R.min(0)) <= 2 * TOL).all(0)
    OK = np.array([serves(W[u]) for u in ids], np.float32)
    while len(out) < 150:
        s = OK @ (g * left).astype(np.float32); q = int(s.argmax())
        if s[q] <= least: break
        w = np.flatnonzero((OK[q] > 0) & left); shape = W[ids[q]]; R = W[w] - shape; Z = W[w] - np.rint((R.max(1) + R.min(1)) / 2)[:, None]; c = np.rint((Z.max(0) + Z.min(0)) / 2).astype(int); ok = serves(c) & left          # the middle of all these often serves more
        if (g * ok).sum() >= s[q]: shape, w = c, np.flatnonzero(ok)
        left[w] = False; r = np.flatnonzero(np.isin(inv, w))
        if len(r) < 2: continue
        R = X[r] - shape; lo, hi = R.max(1) - TOL, R.min(1) + TOL; o = np.array([middle(lo[:, z], hi[:, z]) for z in (0, 1)]); T = np.where((lo <= o) & (o <= hi), 0, np.rint((lo + hi) / 2).astype(int) - o)          # most often in place
        out.append((dict(sigs=list(k), c=(shape + o).reshape(-1).astype(np.int64), Dp=np.zeros((0, 2 * shape.shape[0]), np.int64), Dn=np.zeros((0, 2 * shape.shape[0]), np.int64), P=[], at=dict(zip(r.tolist(), T.tolist()))), [(int(z), 3. + 2 * (t[0] != 0) + 2 * (t[1] != 0)) for z, t in zip(r, T.tolist())]))
    return k, out
def moving(k):
    """parts with axes for all runs of one structure -> the same"""
    X = rows(k).reshape(len(RUNS[k]), -1).astype(np.int32); alt = value(k).astype(np.float32) + NUM * X.shape[1]; s = list(k); out = []
    for i, R in leaves(s, X, alt, 2, np.arange(len(X)))[1]:
        r = fit(s, X[i], alt[i], R=R)
        if not r or not len(r[1]["P"]): continue
        o = train(r[1], X[i], alt[i], 6, lists=LISTS)[1]; B = code(o, X, lists=LISTS, other=1e6)[3]; gain = alt - B - slow(o); z = np.flatnonzero(gain > 0)
        if gain[z].sum() > .6 * partbytes(o): out.append((o, [(int(q), float(B[q])) for q in z]))
    return k, out

def cover(i, phi):
    """the cheapest way to draw item i if a use of part c costs phi[c] beyond its own bytes and time -> bytes, [(first contour, part, use) or (contour, -1, 0) for a stroke]"""
    g, js, plain = ITEMS[i]; L = LIT[i]; n = len(L); INF = 1e9; f = [[INF, INF] for _ in range(n + 1)]; back = [[None, None] for _ in range(n + 1)]; f[0][0] = 0.          # second index: is there an outline of its own?
    for a in range(n):
        for o in (0, 1):
            v = f[a][o]
            if v >= INF: continue
            w = v + L[a] + (-11 if o else OWN[plain])          # contours share the header of an outline
            if w < f[a + 1][1]: f[a + 1][1] = w; back[a + 1][1] = a, o, None, 0
            x = STROKE.get((g, js[a]), INF)
            if v + x < f[a + 1][o]: f[a + 1][o] = v + x; back[a + 1][o] = a, o, -1, 0
            for b, c, z, x in AT[i].get(a, ()):
                x += phi[c] + SLOW[c]
                if ON[c] and v + x < f[b][o]: f[b][o] = v + x; back[b][o] = a, o, c, z
    p, o = n, 0 if f[n][0] <= f[n][1] else 1; v = f[n][o]; out = []
    while p:
        a, q, c, z = back[p][o]
        if c is not None: out.append((a, c, z))
        p, o = a, q
    now = WHOLE[i] + (0 if plain else OWN[0]); v += 3 * plain; return (v, out) if v < now else (now, [])

if __name__ == "__main__":
    T0 = time.time(); src, gl, plan, dst = sys.argv[1:5]; G, ORIG = (pickle.load(open(gl, "rb"))[x] for x in ("glyphs", "bytes")); PL = pickle.load(open(plan, "rb")); LISTS = PL["lists"]; f = TTFont(src, lazy=False); order = f.getGlyphOrder(); uses = PL["uses"]
    skip = {0} | set(build.deltas(f["HVAR"].table, "AdvWidthMap", order)) | set(build.deltas(f["VVAR"].table, "VOrgMap", order)) | (set() if "all" in sys.argv[5:] else text(f)); OWN = 12. + ID + REF, 3. + REF          # an outline of its own next to other parts: for a kanji a hidden glyph, for other glyphs the glyph itself
    for g in build.whole(PL, G, ORIG): del uses[g]
    ITEMS = [(g, tuple(range(len(G[g]))), True) for g in range(len(G)) if G[g] and g not in uses and g not in skip]
    for g, u in uses.items(): r = tuple(sorted({*range(len(G[g]))} - {j for x in u for j in x[0]})); ITEMS += [(g, r, False)] if r else []
    C = [[contour(G[g][j]) for j in js] for g, js, _ in ITEMS]
    def outline(i): g, js, _ = ITEMS[i]; return [build.weight([G[g][j]]) for j in js], build.weight([G[g][j] for j in js])
    with pool() as p: LIT, WHOLE = zip(*p.map(outline, range(len(ITEMS)), 16))
    now = sum(WHOLE) + OWN[0] * sum(not x[2] for x in ITEMS); log(f"{sum(x[2] for x in ITEMS)} glyphs without parts, {sum(not x[2] for x in ITEMS)} outlines left next to parts, {now:.0f} bytes")
    RUNS = collections.defaultdict(list)
    for i, c in enumerate(C):
        for a in range(len(c)):
            for b in range(a + 1, min(len(c), a + RUN) + 1): RUNS[tuple(s for s, _ in c[a:b])].append((i, a))
    RUNS = {k: v for k, v in RUNS.items() if len(v) > 1}; big = sorted(RUNS, key=lambda k: -len(RUNS[k])); CAND = []; many = []
    for k in big:
        v = value(k)
        if len(v) >= 8 and np.maximum(v - 12, 0).sum() > 2.5 * v.mean() + 60: many.append(k)
    with pool() as p:
        for fn, ks in (still, big), (moving, many):
            for k, r in p.imap(fn, ks, 1 if fn is moving else 4): CAND += [(k, o, u) for o, u in r]
            log(f"{len(ks)} structures, {len(CAND)} parts to choose from")
    def price(c): k, o, _ = CAND[c]; return partbytes(o) + ID if len(o["P"]) else fixed(k, o["c"])
    M = PL["parts"]; model = lambda k: dict(zip(("sigs", "c", "Dp", "Dn", "P"), [M[k][0], *map(np.asarray, M[k][1:4]), list(M[k][4])])); keys = [k for k, m in M.items() if len(m[0]) == 1 and len(m[4])]
    with pool() as p: PART = np.array(p.map(price, range(len(CAND)), 16), float)
    W = worth(G, [(g, j) for g, js, _ in ITEMS for j in js], [model(k) for k in keys], LISTS, JOBS); plain = lambda g, j: NUM * 4 * len(G[g][j][1])          # the time to read an outline of its own counts for nothing here
    STROKE = {x: b - plain(*x) for x, (_, b, q) in W.items() if q >= 0}; WITH = {x: keys[q] for x, (_, _, q) in W.items()}; SLOW = [slow(o) - NUM * len(o["c"]) for _, o, _ in CAND]
    log(f"{len(STROKE)} contours can be drawn as strokes"); AT = [collections.defaultdict(list) for _ in ITEMS]; ON = np.ones(len(CAND), bool); phi = np.zeros(len(CAND)); best = None
    for c, (k, o, u) in enumerate(CAND):
        for z, x in u: i, a = RUNS[k][z]; AT[i][a].append((a + len(k), c, z, x))
    for r in range(14):          # every part is paid for by its uses, in equal shares
        n = np.zeros(len(CAND)); S = [cover(i, phi) for i in range(len(ITEMS))]; tot = sum(v for v, _ in S)
        for _, u in S:
            for _, c, _ in u:
                if c >= 0: n[c] += 1; tot -= phi[c]
        tot += PART[n > 0].sum(); best = min(best or (1e18,), (tot, r, S), key=lambda x: x[0]); new = PART / np.where(n > 0, n, 1.5); phi = (phi + new) / 2 if r else new
        if r > 4: ON &= n > 0
    tot, _, S = best; use = collections.defaultdict(list); lone = collections.defaultdict(list)
    for i, (_, u) in enumerate(S):
        g, js, _ = ITEMS[i]
        for a, c, z in u:
            if c >= 0: use[c].append(z)
            else: lone[WITH[g, js[a]]].append((g, js[a]))
    kind = collections.Counter(); m = 0
    def write(key, o, who, X, T=None):
        if T is not None: return [uses.setdefault(g, []).append((js, key, 0, [], tuple(t))) for (g, js), t in zip(who, T)]
        A, T, L, B, _ = code(o, X, width=3, lists=LISTS, other=1e6); z = np.flatnonzero(B > 1e5)          # a wider search may miss what the one for the price found
        if len(z): A[z], T[z], L[z], B[z], _ = code(o, X[z], lists=LISTS, other=1e6); assert (B < 1e5).all(), key
        for (g, js), a, t, l in zip(who, A.tolist(), T.tolist(), L.tolist()): uses.setdefault(g, []).append((js, key, l if any(a) else 0, a, tuple(t)))
    for c, zs in use.items():
        k, o, _ = CAND[c]; key = "shared", m; m += 1; at = [RUNS[k][z] for z in zs]; who = [(ITEMS[i][0], ITEMS[i][1][a:a + len(k)]) for i, a in at]; X = rows(k).reshape(len(RUNS[k]), -1)[zs].astype(np.int32); M[key] = tuple(o[x] for x in ("sigs", "c", "Dp", "Dn", "P")); kind["with axes" if len(o["P"]) else "without axes"] += 1; write(key, o, who, X, None if len(o["P"]) else [o["at"][z] for z in zs])
    for k, w in lone.items(): write(k, model(k), [(g, (j,)) for g, j in w], single(G, w))
    for u in uses.values(): u.sort(key=lambda u: u[0])
    log(f"{dict(kind)} parts for {sum(map(len, use.values()))} uses, {sum(map(len, lone.values()))} strokes: {now:.0f} -> {tot:.0f} bytes"); pickle.dump(PL, open(dst, "wb"), 4)
