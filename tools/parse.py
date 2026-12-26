"""Assign each glyph's contours to the parts named by its IDS decomposition.

usage: parse.py GLYPHS.pkl LABELS.pkl IDS.txt OUT.pkl
A binary node AB over a contour set is split so that one child is a contiguous run in drawing
order and the other is the rest.  Splits are scored by geometry (does the layout agree with the
IDC?) plus how often that part is seen with that contour multiset; the statistics are re-estimated
over all glyphs for a few rounds.  Then children that decompose further are split the same way.
OUT: list of nodes (gid, comp, slot, contour index tuple, parent node or -1, children nodes)
"""
import sys, os, pickle, math, collections, random
from multiprocessing import get_context
Pool = get_context('fork').Pool  # workers read the big tables from the parent
import numpy as np

HLR, HTB = "⿰", "⿱"
def canon(sig): return min(sig[i:] + sig[:i] for i in range(len(sig)))

def loadIDS(path):
    T = collections.defaultdict(list)
    for line in open(path, encoding="utf-8"):
        if line[0] in "#;": continue
        f = line.rstrip("\n").split("\t")
        if len(f) < 3: continue
        for b in f[2:]:
            t = b.split("[")[0]
            if t and t != f[1] and 0x2FF0 <= ord(t[0]) <= 0x2FFB and t not in T[f[1]]: T[f[1]].append(t)
    return T
def splitTop(s):
    """'⿰AB' -> (idc, 'A', 'B'), where A and B are characters or IDS strings; ternaries nest."""
    def end(i):
        c = ord(s[i]); i += 1
        for _ in range(3 if c in (0x2FF2, 0x2FF3) else 2 if 0x2FF0 <= c <= 0x2FFB else 0): i = end(i)
        return i
    a = end(1); b = end(a)
    if s[0] in "⿲⿳": return s[0], s[1:a], {"⿲": HLR, "⿳": HTB}[s[0]] + s[a:end(b)]
    return s[0], s[1:a], s[a:b]
L = [chr(0x1100 + i) for i in range(19)]; V = [chr(0x1161 + i) for i in range(21)]; TT = [""] + [chr(0x11A8 + i) for i in range(27)]
def decomps(comp):
    if len(comp) > 1:
        try: return [splitTop(comp)]
        except IndexError: return []
    u = ord(comp)
    if 0xAC00 <= u <= 0xD7A3:
        s = u - 0xAC00; l, v, t = L[s // 588], V[s % 588 // 28], TT[s % 28]
        i = V.index(v); idc = "⿰" if i in (0, 1, 2, 3, 4, 5, 6, 7, 20) else "⿱" if i in (8, 12, 13, 17, 18) else "⿽"
        return [("⿱", chr(u - TT.index(t)), t)] if t else [(idc, l, v)]
    out = []
    for t in IDS.get(comp, []):
        try: out.append(splitTop(t))
        except IndexError: pass
    return out

def shape(c):
    """signature plus stroke direction; the light master is thin, so direction is stable"""
    w, h = c[1].max(0) - c[1].min(0)
    return canon(c[0]) + ("-" if w > 3 * h else "|" if h > 3 * w else "o")

class Splitter:
    """scores batches of masks (row = True where the contour belongs to child A)"""
    def __init__(self, cs, ids, idc):
        self.idc = idc; self.n = len(ids); self.h = np.array([H[SIG[i]] for i in ids], np.uint64)
        lo = np.array([np.minimum(cs[i][1].min(0), cs[i][2].min(0)) for i in ids]); hi = np.array([np.maximum(cs[i][1].max(0), cs[i][2].max(0)) for i in ids])
        self.lo, self.hi, self.c = lo, hi, (lo + hi) / 2; cx, cy = self.c.T
        R = cx[:, None] > cx[None] - 15; D = cy[:, None] < cy[None] + 15  # a not left of b; a not above b
        self.M = (R if idc in "⿰⿲" else D if idc in "⿱⿳" else (R & D) if idc == "⿽" else None)
        if self.M is not None: self.M = self.M.astype(float)
    def geom(self, A):
        B = ~A; nA, nB = A.sum(1), B.sum(1)
        runs = (np.diff(np.pad(A, ((0, 0), (1, 1))).astype(int), axis=1) == 1).sum(1); rb = (np.diff(np.pad(B, ((0, 0), (1, 1))).astype(int), axis=1) == 1).sum(1)
        g = .7 * np.minimum(runs + rb - 2, 4)
        if self.M is not None:
            bad = ((A.astype(float) @ self.M) * B).sum(1); return g + 6 * bad / (nA * nB) + 1.5 * np.minimum(bad, 4)
        if self.idc == "⿻": return g
        def box(m): return np.where(m[..., None], self.lo, 1e5).min(1), np.where(m[..., None], self.hi, -1e5).max(1)
        (al, ah), (bl, bh) = box(A), box(B); idc = self.idc
        # sides on which the outer part does not close: the inner may stick out there
        o = dict(L=idc in "⿹⿽", B=idc in "⿵⿸⿹", R=idc in "⿷⿸⿺", T=idc in "⿶⿺")
        ex = [al[:, 0] - bl[:, 0], al[:, 1] - bl[:, 1], bh[:, 0] - ah[:, 0], bh[:, 1] - ah[:, 1]]
        for e, k in zip(ex, "LBRT"): g = g + np.clip((e - (150 if o[k] else 15)) / 30, 0, 4)
        # outer strokes must not sit well inside the inner part's box
        m = 40; ins = ((self.c[None] > bl[:, None] + m) & (self.c[None] < bh[:, None] - m)).all(2) & A
        span = ((self.hi - self.lo)[None] > .9 * (bh - bl)[:, None]).any(2)  # a frame stroke spans the inner box
        g = g + 2.5 * np.minimum((ins & ~span).sum(1), 4)
        # inner strokes should not be larger than the inner's surroundings
        return g + 3 * ((bh - bl) > 1.02 * (ah - al)).all(1)
    def best(self, comp, a, b, stat):
        n = self.n; i, j = np.triu_indices(n + 1, 1); r = np.arange(n)
        m = (r >= i[:, None]) & (r < j[:, None]); m = m[(j - i) < n]; 
        geo = []
        for key in (self.c[:, 0], -self.c[:, 1], self.lo[:, 0], -self.hi[:, 1]):  # cuts by position, not drawing order
            o = np.empty(n, int); o[np.argsort(key, kind="stable")] = r; geo.append(o < np.arange(1, n)[:, None])
        m = np.unique(np.concatenate([m, ~m] + geo), axis=0)
        one = np.eye(n, dtype=bool); p, q = np.triu_indices(n, 1); moves = np.concatenate([one, one[p] | one[q]])
        ra, rb = lookup(stat, a, self.idc + "0"), lookup(stat, b, self.idc + "1")
        def score(m):
            g = self.geom(m); tot = self.h.sum(dtype=np.uint64); ka = (m * self.h).sum(1, dtype=np.uint64); kb = tot - ka
            s = -g
            if stat: s = s + np.array([ra(x) for x in ka.tolist()]) + np.array([rb(x) for x in kb.tolist()])
            k = int(s.argmax()); return s, ka, kb, g
        s, ka, kb, g = score(m); top = np.argsort(-s)[:3]; res = None
        for t in top:
            cur = (s[t], m[t], ka[t], kb[t], g[t])
            for _ in range(4):
                mm = m[t] ^ moves if _ == 0 else cur[1] ^ moves; mm = mm[mm.any(1) & ~mm.all(1)]
                s2, a2, b2, g2 = score(mm); k = int(s2.argmax())
                if s2[k] <= cur[0] + 1e-9: break
                cur = (s2[k], mm[k], a2[k], b2[k], g2[k])
            if res is None or cur[0] > res[0]: res = cur
        return res

def lookup(stat, comp, slot):
    """log-probability of a contour multiset for this part; unseen ones cost less for parts that vary a lot (Good-Turing)"""
    a = stat.get((comp, slot)); b = stat.get(comp); cache = {}
    nb = b[1] if b else 0; ub = .1 * ((len(b[0]) if b else 0) + 1) / (nb + 2)
    na = a[1] if a else 0
    def f(key):
        if key not in cache:
            pb = ((b[0].get(key, 0) if b else 0) + ub) / (nb + 1)  if b and b[0].get(key) else ub
            cache[key] = math.log(((a[0].get(key, 0) if a else 0) + 2 * pb) / (na + 2) * .9 + .1 * pb)
        return cache[key]
    return f

def job(items):
    global SIG; out = []
    for (gid, comp, ids) in items:
        cs = G[gid]; best = None; SIG = {i: shape(cs[i]) for i in ids}
        for idc, a, b in decomps(comp):
            r = Splitter(cs, ids, idc).best(comp, a, b, STAT)
            if r and (best is None or r[0] > best[0]): best = (float(r[0]), idc, a, b, r[1], int(r[2]), int(r[3]), float(r[4]))
        out.append(best)
    return out

if __name__ == "__main__":
    src, lab, ids, dst = sys.argv[1:]; np.seterr(over="ignore")
    G = pickle.load(open(src, "rb"))["glyphs"]; LAB = pickle.load(open(lab, "rb")); IDS = loadIDS(ids)
    rnd = random.Random(1); H = {}
    for g in G:
        for c in g: H.setdefault(shape(c), rnd.getrandbits(60))
    HAN = lambda u: 0x2E80 <= u <= 0x2FDF or 0x3400 <= u <= 0x9FFF or 0xF900 <= u <= 0xFAFF or u >= 0x20000 or 0xAC00 <= u <= 0xD7A3
    import unicodedata
    nodes = []; front = []; stat = {}
    for gid, u in sorted(LAB.items()):
        if gid < len(G) and HAN(u) and G[gid]:
            c = unicodedata.normalize("NFKC", chr(u)) if u < 0x3000 or 0xF900 <= u <= 0xFAFF else chr(u)
            nodes.append([gid, c, "", tuple(range(len(G[gid]))), -1, ()]); front.append(len(nodes) - 1)
    base = collections.defaultdict(lambda: [collections.Counter(), 0])
    def add(b, comp, slot, key, w=1):
        for k in ((comp, slot), comp): b[k][0][key] += w; b[k][1] += w
    for i in front: gid, c, *_ = nodes[i]; add(base, c, "", sum(H[shape(x)] for x in G[gid]) % 2**64)
    n = os.cpu_count(); depth = 0
    while front and depth < 5:
        items = [(nodes[i][0], nodes[i][1], nodes[i][3]) for i in front if len(nodes[i][3]) > 1 and decomps(nodes[i][1])]
        idx = [i for i in front if len(nodes[i][3]) > 1 and decomps(nodes[i][1])]
        if not items: break
        stat = {k: (v[0], v[1]) for k, v in base.items()} if depth else {}
        chunks = [items[i::n * 4] for i in range(n * 4)]
        for it in range(4):
            STAT = stat
            with Pool(n) as p: res = p.map(job, chunks, 1)
            R = [None] * len(items)
            for i, r in enumerate(res): R[i::n * 4] = r
            nb = collections.defaultdict(lambda: [collections.Counter(), 0])
            for k, v in base.items(): nb[k][0].update(v[0]); nb[k][1] = v[1]
            for r in R:
                if r: add(nb, r[2], r[1] + "0", r[5]); add(nb, r[3], r[1] + "1", r[6])
            stat = {k: (v[0], v[1]) for k, v in nb.items()}
            print("depth", depth, "round", it, "nodes", len(items), "mean score %.3f" % np.mean([r[0] for r in R if r]), flush=True)
        base = nb; front = []
        for i, r in zip(idx, R):
            if not r: continue
            sc, idc, a, b, m, ka, kb, g = r; ids_ = nodes[i][3]
            run = tuple(x for x, y in zip(ids_, m) if y); rest = tuple(x for x, y in zip(ids_, m) if not y)
            k = len(nodes); nodes.append([nodes[i][0], a, idc + "0", run, i, ()]); nodes.append([nodes[i][0], b, idc + "1", rest, i, ()])
            nodes[i][5] = (k, k + 1); nodes[i].append(sc); front += [k, k + 1]
        depth += 1
    pickle.dump(nodes, open(dst, "wb"), 4); print("nodes", len(nodes))
