"""Find groups of references that several glyphs have in common, and move each group into a hidden glyph that is itself a composite.
There is one level of nesting: a group refers only to parts.

A glyph ID below 65,536 is worth something: a group that has one takes the place of a composite, which then leaves its neighbours in cmap, and that costs
up to 24 bytes, more with every group.  Without one, each reference to the group takes 2 bytes more, so groups with few uses stand above 65,535.  Where a
glyph can't go there, what is left of it outside its parts stays in the glyph itself, which makes room for a group.  The search is in nest.cc.
usage: nest.py ORIGINAL.otf GLYPHS.pkl LABELS.pkl PLAN.pkl OUT.pkl [USE]
USE: what a reference to a group counts for, 7 bytes if not given.  It takes 3; the rest is for the time to draw it, which leaves out groups that save little.
OUT: dict(groups=[[(part, axis values, translation), ...]], low=how many of them, from the first, need a glyph ID below 65,536,
          glyphs={glyph: dict(groups=[(group, dx, dy)], refs=[(part, axis values, translation, contours)], members=[[contours of each reference of a group], ...])},
          kept=glyphs that stay whole because composing them saves nothing, own=glyphs that keep what is left of their outline)"""
import collections, ctypes, gc, os, pickle, sys, time, numpy as np
from fontTools.ttLib import TTFont
import build, layout
from fit import rot
AX = build.NAX; TOL = 2.; HIDDEN = 7          # bytes of a hidden glyph besides its references: its offset in VARC and its side bearings
L = ctypes.CDLL(os.environ.get("NEST", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../work/nest.so"))); L.world.restype = L.solve.restype = L.result.restype = ctypes.c_void_p; L.net.restype = ctypes.c_long
def log(*a): print(f"[{time.time() - T0:4.0f} s]", *a, flush=True)
def ptr(a): assert a.flags.c_contiguous; return a.ctypes.data_as(ctypes.c_void_p)
def i32(a): return np.ascontiguousarray(a, np.int32)
def width(sig): return sum(1 if x == "l" else 3 for x in sig)

def outlines(us, sigs, Q):
    """the contours of all uses of a part as rows of light and bold points, in the order of the part; each contour starts where it comes closest to what is drawn, Q"""
    X = np.empty(Q.shape); o = 0
    for q, s in enumerate(sigs):
        by = collections.defaultdict(list); w = width(s)
        for i, u in enumerate(us): by[G[u[0]][u[1][q]][0]].append(i)
        for raw, idx in by.items(): m, offs = rot(raw); assert m == s; c = np.array([G[us[i][0]][us[i][1][q]][1:3] for i in idx]); E = np.array([np.roll(c, -f, 2) for f in offs]); X[idx, :, o:o + w] = E[np.abs(E - Q[idx, :, o:o + w]).max((2, 3, 4)).argmin(0), np.arange(len(idx))]
        o += w
    return np.rint(X)
class World:
    """the plan as flat arrays for nest.cc, in the order of the parts, without the glyphs that stay whole"""
    def __init__(s, PL, kept):
        by = collections.defaultdict(list); left = collections.defaultdict(list); two = {l: i > 127 for i, l in enumerate(PL["lists"])} | {0: False}
        for g, us in PL["uses"].items():
            if g in kept: continue
            for js, key, l, A, t in us: by[key].append((g, tuple(js), l, A, t))
            r = build.rest(g, us, G)
            if r: left[tuple(sorted((c[0], c[1].round().astype(int).tobytes(), c[2].round().astype(int).tobytes()) for c in r))].append(g)
        s.keys = sorted(by, key=repr); s.single = sorted(v[0] for v in left.values() if len(v) == 1); s.kept = kept; s.who = [u[:2] for k in s.keys for u in by[k]]; n = [len(by[k]) for k in s.keys]; at = np.cumsum([0] + n); N = int(at[-1])
        s.A = np.zeros((N, AX), np.int32); s.t = np.zeros((N, 2), np.int32); s.cost = np.zeros(N, np.int32); s.rp = i32(np.repeat(np.arange(len(n)), n)); s.pstart = i32(at); s.lists = np.array(PL["lists"], np.uint32)
        sig = {}; pcptr = [0]; pcsig = []; pcoff = []; pclen = []; rl = []; rp = [0]; kptr = [0]; P = []; c_ = []; Dp_ = []; Dn_ = []; X = []; Y = []; rx = []; pos = 0; miss = 0
        for q, k in enumerate(s.keys):
            sigs, c, Dp, Dn, p = PL["parts"][k]; K = len(p); us = by[k]; z = slice(at[q], at[q + 1]); A = s.A[z]; t = s.t[z]; W = len(c) // 4; cols = []; o = 0
            for i, u in enumerate(us): A[i, :len(u[3])] = u[3]; t[i] = u[4]
            L.listed(len(us), ptr(A), ptr(np.array([u[2] for u in us], np.uint32)), ptr(np.array([two[u[2]] for u in us], np.uint8)), ptr(s.cost[z])); s.cost[z] += 2 * (t != 0).sum(1)
            for x in sigs:          # rows contour by contour, the light points and then the bold ones
                w = width(x)
                if x not in sig: m, off = rot(x); assert m == x; sig[x] = len(sig); rl += off; rp.append(len(rl))
                pcsig.append(sig[x]); pcoff.append(4 * o); pclen.append(w); cols += [*range(2 * o, 2 * (o + w)), *range(2 * (W + o), 2 * (W + o + w))]; o += w
            c = np.asarray(c, float); Dp, Dn = (np.asarray(d, float).reshape(K, 4 * W) for d in (Dp, Dn)); Z = A[:, :K] / np.array(p, float).reshape(1, K); y = c + np.maximum(Z, 0) @ Dp + np.maximum(-Z, 0) @ Dn + np.tile(t, 2 * W)
            x = outlines(us, sigs, y.reshape(len(us), 2, -1, 2)).reshape(len(us), -1)[:, cols]; y = y[:, cols]; miss += int((np.abs(y - x).max(1) > TOL + 1e-6).sum())
            pcptr.append(len(pcsig)); X.append(x.astype(np.int16).ravel()); Y.append(y.ravel()); rx.append(pos + 4 * W * np.arange(len(x))); pos += x.size; kptr.append(kptr[-1] + K); P += list(p); c_.append(c[cols]); Dp_.append(Dp[:, cols].ravel()); Dn_.append(Dn[:, cols].ravel())
        assert not miss; gl = np.array([w[0] for w in s.who]); s.glyphs = np.unique(gl); s.rg = i32(np.searchsorted(s.glyphs, gl)); s.gref = i32(np.lexsort(([min(w[1]) for w in s.who], s.rg))); s.gptr = i32(np.concatenate([[0], np.cumsum(np.bincount(s.rg))])); s.char = i32([LAB.get(g, -1 - g) for g in s.glyphs.tolist()])
        s.X, s.Y, s.c, s.Dp, s.Dn = np.concatenate(X), np.concatenate(Y), np.concatenate(c_), np.concatenate(Dp_ + [np.zeros(1)]), np.concatenate(Dn_ + [np.zeros(1)]); s.rx = np.concatenate(rx).astype(np.int64); s.pcptr, s.pcsig, s.pcoff, s.pclen, s.rotptr, s.rot, s.kptr, s.P = map(i32, (pcptr, pcsig, pcoff, pclen, rp, rl, kptr, P or [0]))
        s.over = len(G) + len(s.keys) + len(left) - 65536; log(f"{len(s.keys)} parts, {len(left)} outlines left, {len(s.glyphs)} composites, {len(kept)} glyphs stay whole; {N} references, {s.cost.sum()} bytes")
        s.w = ctypes.c_void_p(L.world(len(s.glyphs), N, len(n), ctypes.c_double(TOL), len(s.lists), *map(ptr, (s.lists, s.rg, s.rp, s.cost, s.t, s.A, s.rx, s.pstart, s.pcptr, s.pcsig, s.pcoff, s.pclen, s.X, s.Y, s.rotptr, s.rot, s.gptr, s.gref, s.char, s.kptr, s.P, s.c, s.Dp, s.Dn))))
    def order(s, src):
        """what the glyph order depends on; see layout.py"""
        f = TTFont(src, lazy=False, recalcBBoxes=False, recalcTimestamp=False); names = f.getGlyphOrder(); HW, VO = (build.deltas(f[t].table, a, names) for t, a in (("HVAR", "AdvWidthMap"), ("VVAR", "VOrgMap"))); main, limit, _ = layout.places(f, range(len(names)), HW, VO); s.at = np.array(sorted(main, key=main.get))
        z = np.array(limit)[s.at]; s.seq = i32([main[g] for g in s.at.tolist()]), i32(np.where(np.isin(s.at, s.glyphs), z, np.minimum(z, 3))), i32(np.isin(s.at, s.single)); s.bare = np.setdiff1d(s.single, s.at)          # bare: without a character, so that they can stand anywhere
    def zones(s, premium):
        """if a glyph ID below 65,536 is worth `premium` bytes: how many the order leaves for groups, what it costs, and the glyphs that keep their outline"""
        r = np.zeros(2); z = np.zeros(len(s.at), np.int32); L.zones(len(z), *map(ptr, s.seq), 3, ctypes.c_double(premium), ptr(r), ptr(z)); return int(r[0]) + len(s.bare) - s.over, float(r[1]) - 4 * len(s.bare), sorted([*s.bare.tolist(), *s.at[(s.seq[2] > 0) & (z < 4)].tolist()])

def solve(w, x): s = ctypes.c_void_p(L.solve(w.w, HIDDEN, x, 2)); s.x = x; s.low = L.lows(s); s.net = L.net(s) + x * s.low; return s          # x: what a glyph ID below 65,536 is worth
def capped(w, x):
    """the best solution for which there is room, where these glyph IDs are worth as little as possible.  x: where to start -> solution, x"""
    lo, hi, best, step = 0, None, None, 1
    while hi is None or lo < hi:
        s = solve(w, x)
        if s.low > w.zones(x)[0]: lo = x + 1; L.discard(s)
        else:
            if best: L.discard(best)
            hi, best = x, s
        x = x + step if hi is None else max(lo, hi - step) if hi - lo > step else (lo + hi) // 2; step *= 2
    return best, hi
def search(w, rounds=4):
    """first the codes there are, also of other uses of a part, then codes fitted to several outlines at once"""
    show = lambda: f"{s.net} bytes saved, {L.live(s)} groups, {s.low} of them with a glyph ID below 65,536, which is worth {x}"; L.links(w.w, 3); s, x = capped(w, 6); log("with the codes there are:", show())
    for r in range(rounds):
        m = L.propose(w.w, s, ctypes.c_double(3.9), 2); L.discard(s); s, x = (solve(w, x), x) if r else capped(w, x); log(f"round {r + 1}: {m} groups with new codes to choose from;", show())
        if m < 1000: break
    return s if s.low <= w.zones(x)[0] else capped(w, x)[0]
def extract(w, s):
    n = np.zeros(6, np.int32); f = ctypes.c_void_p(L.result(w.w, s, ptr(n))); z = lambda *a: np.zeros(a, np.int32); size, home, gp, gA, gt, uh, ug, ud, un, uc, left = z(n[0]), z(n[0]), z(n[1]), z(n[1], AX), z(n[1], 2), z(n[2]), z(n[2]), z(n[2], 2), z(n[2]), z(n[3]), z(n[4])
    L.results(f, *map(ptr, (size, home, gp, gA, gt, uh, ug, ud, un, uc, left))); assert not n[5]; K = np.diff(w.kptr); nc = np.diff(w.pcptr); first = np.concatenate([[0], np.cumsum(nc[w.rp])]); of = np.repeat(np.arange(len(w.rp)), nc[w.rp]); at = np.concatenate([[0], np.cumsum(size)]).tolist(); gl = w.glyphs.tolist()
    code = [(w.keys[p], tuple(a[:k]), tuple(t)) for p, k, a, t in zip(gp.tolist(), K[gp].tolist(), gA.tolist(), gt.tolist())]; glyphs = {g: dict(groups=[], refs=[], members=[]) for g in gl}; contour = [w.who[r][1][c] for r, c in zip(of[uc].tolist(), (uc - first[of[uc]]).tolist())]; q = 0; ncp = nc[gp].tolist()
    for h, g, (dx, dy) in zip(uh.tolist(), ug.tolist(), ud.tolist()):
        M = []
        for j in range(at[g], at[g + 1]): M.append(tuple(contour[q:q + ncp[j]])); q += ncp[j]
        glyphs[gl[h]]["groups"].append((g, dx, dy)); glyphs[gl[h]]["members"].append(M)
    for r, p, a, t in zip(left.tolist(), w.rp[left].tolist(), w.A[left].tolist(), w.t[left].tolist()): glyphs[w.who[r][0]]["refs"].append((w.keys[p], tuple(a[:K[p]]), tuple(t), w.who[r][1]))
    n = np.bincount(ug, minlength=len(size)); order = np.argsort(-n, kind="stable").tolist(); to = {g: i for i, g in enumerate(order)}; low = int((2 * n > s.x).sum())
    for d in glyphs.values(): d["groups"] = [(to[g], x, y) for g, x, y in d["groups"]]
    log(f"{len(size)} groups for {len(uh)} uses in {len(set(uh.tolist()))} glyphs; {low} groups need a glyph ID below 65,536"); return dict(groups=[code[at[g]:at[g + 1]] for g in order], low=low, glyphs=glyphs, kept=sorted(w.kept))

if __name__ == "__main__":
    T0 = time.time(); src, gl, lab, plan, dst = sys.argv[1:6]; gc.disable(); D = pickle.load(open(gl, "rb")); G = D["glyphs"]; LAB = pickle.load(open(lab, "rb")); PL = pickle.load(open(plan, "rb")); w = World(PL, build.whole(PL, G, D["bytes"])); w.order(src); L.use_cost(int(sys.argv[6]) if len(sys.argv) > 6 else 7); s = search(w); R = extract(w, s); lo, hi = 0, 25
    while hi - lo > .05: mid = (lo + hi) / 2; lo, hi = (lo, mid) if w.zones(mid)[0] >= R["low"] else (mid, hi)          # the cheapest order with room for all groups
    R["own"] = w.zones(hi)[2]; log(f"{s.net} of {w.cost.sum()} bytes saved, {s.net / w.cost.sum():.1%}; {len(R['own'])} glyphs keep an outline"); pickle.dump(R, open(dst, "wb"), 4)
