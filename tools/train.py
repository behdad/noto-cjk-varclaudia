"""Train the parts once more, now that all their uses and the axis lists are known.

assign.py trains with a sample of the uses, and each use pulls the outlines towards the code it has.  Such a training ends where no use changes its code any
more.  Here all uses take part, and those that a cheaper code misses by little also pull towards that one, as if they had it already.  The loss is a power of
the residuals that rises from 2 to 8 in the course of a cycle: the low powers move the outlines far, the high ones care for the worst coordinates.  After
every step, train.cc brings the codes up to date.  A part changes only if it and its uses then take fewer bytes.  Between two trainings, each use moves
to the part of the same structure that is now the cheapest for it, and parts that don't pay for themselves any more go.

What thin.py left out stays out: coordinates that are tied to each other stay so, and so do directions that are the same for light and bold, or that do
nothing in light.
usage: train.py GLYPHS.pkl PLAN.pkl OUT.pkl     JOBS: number of processes"""
import collections, ctypes, os, pickle, sys, time, numpy as np
from multiprocessing import get_context
from assign import standard
from fit import prep, refbytes
from parts import LEN, changes, code, keep, partbytes, prices, sides, slow
TOL = 2.; NONE = 1e5          # units; bytes from which on there is no code
MISS = 40.          # bytes: what a use without a code counts for while the outlines move
CYCLE = [2] * 24 + [4] * 8 + [6] * 5 + [8] * 3          # powers of the residuals
CYCLES = 4, 4, 4, 4, 4, 24; LEAST = .0002          # how many cycles at most, in each training; what a cycle has to save, as a share: a part that saves less in two in a row is done
PULL = {2: (8, 4, 8), 4: (8, 3, 8), 6: (2, 3, 8), 8: (1, 3, 8)}          # for each power: how strongly near misses pull, up to which worst error, and how fast that falls with the error
_lib = ctypes.CDLL(os.environ.get("TRAIN", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../work/train.so"))); _p = lambda a: a.ctypes.data_as(ctypes.c_void_p)
def i32(a): return np.ascontiguousarray(a, np.int32)
def f32(a): return np.ascontiguousarray(a, np.float32)

class Part:
    """an outline with its directions in one array: the average, then the positive and the negative ones; and what must stay as it is"""
    def __init__(s, o):
        s.o = o; s.K = len(o["P"]); s.h = h = len(o["c"]) // 2; s.D = i32(np.concatenate([o["c"][None], o["Dp"], o["Dn"]])); s.P = i32(o["P"]); s.rep, s.off = ties(o)
        light, bold = (np.concatenate(z) for z in zip(sides(o["Dp"]), sides(o["Dn"]))); s.kind = np.concatenate([[0], np.where(light & ~bold, 1, np.where(bold & ~light, 2, 0))]).astype(np.uint8)
    def moved(s, D): p = object.__new__(Part); p.__dict__.update(s.__dict__, D=D, o=dict(s.o, c=D[0].astype(np.int64), Dp=D[1:1 + s.K].astype(np.int64), Dn=D[1 + s.K:].astype(np.int64))); return p
def ties(o):
    """coordinates that keep their distance from the one before them in the contour at every weight and in every direction -> for each one, the first of those tied to it, and the distance"""
    h = len(o["c"]) // 2; still = changes(o)[0].ravel() == 0; rep = np.arange(h); p = 0
    for s in o["sigs"]:
        n = sum(LEN[x] for x in s)
        for i in range(2 * p + 2, 2 * (p + n)):
            if still[i]: rep[i] = rep[i - 2]
        for i in (2 * p, 2 * p + 1):          # a contour that ends in a curve comes back to its first point
            if s[-1] == "c" and still[i]: rep[2 * p:2 * (p + n)][rep[2 * p:2 * (p + n)] == rep[i + 2 * n - 2]] = i
        p += n
    c = np.asarray(o["c"]); rep = np.concatenate([rep, rep + h]); return i32(rep), i32(c - c[rep])

class Codes:
    """values A, translations T, axis lists L and bytes B of uses, and their near misses: the fit An of a cheaper code, and its worst error En"""
    def __init__(s, A, T, L, B): s.A, s.T, s.L, s.B = i32(A).copy(), i32(T).copy(), np.ascontiguousarray(L, np.int64).copy(), f32(B).copy(); s.An = np.zeros((len(A), s.A.shape[1] + 2), np.float32); s.En = np.full(len(A), 1e9, np.float32)
    def copy(s): c = object.__new__(Codes); c.__dict__.update({k: v.copy() for k, v in s.__dict__.items()}); return c
class Job:
    """one part and the different outlines X of its uses, each with the number w of uses that have it"""
    def __init__(s, X, w, lists): s.X, s.w, s.lists = i32(X), w.astype(np.float32), lists; s.wt = np.full(X.shape, 1 / X.shape[1], np.float32); s.seed = 0; s.lost = np.zeros(len(X), int); s.need = np.ones(len(X), np.float32)
    def value(s, p, c): return float(s.w.astype(float) @ np.minimum(c.B, MISS)) + float(s.w.sum()) * slow(p.o) + partbytes(p.o), not (c.B >= NONE).any()          # and whether all uses have a code
    def look(s, p, c, how=3, per=4): s.seed += 1; how = np.broadcast_to(np.uint8(how), len(s.X)).copy(); D = p.D; _lib.search(*map(ctypes.c_int, (len(s.X), 2 * p.h, p.K)), *map(_p, (s.X, D[0], D[1:1 + p.K].copy(), D[1 + p.K:].copy(), p.P)), ctypes.c_double(TOL), len(s.lists), _p(s.lists), per, ctypes.c_uint64(s.seed), *map(_p, (how, c.A, c.T, c.L, c.B, c.An, c.En, s.wt)))
    def fit(s, p, c, power, its=6, sweeps=2):
        """the outlines for these codes.  Uses that have lost theirs pull towards their near miss, more strongly each time"""
        ok = c.B < NONE; s.lost[ok] = 0; bad = ~ok & (c.En < 8); s.lost[~ok] += 1; a, e, q = PULL.get(power, (0, 0, 0)); near = ok & (c.En < e); K = p.K
        A = np.concatenate([c.A[ok], c.An[bad][:, :K], c.An[near][:, :K]]); T = np.concatenate([c.T[ok], c.An[bad][:, K:], c.An[near][:, K:]]); v = s.w * s.need; w = np.concatenate([v[ok], v[bad] * 2. ** np.minimum(s.lost[bad] - 1, 14), a * v[near] * (TOL / c.En[near]) ** q]); X = np.concatenate([s.X[z] for z in (ok, bad, near)])
        Z = f32(A / p.P); W = np.concatenate([np.ones((len(A), 1), np.float32), np.maximum(Z, 0), np.maximum(-Z, 0)], 1); on = W != 0; at = i32(np.concatenate([[0], np.cumsum(on.sum(1))])); D = p.D.copy()
        _lib.refit(len(X), 2 * p.h, len(D), *map(_p, (f32(X - np.tile(T, p.h)), f32(w), at, i32(np.nonzero(on)[1]), W[on], D)), ctypes.c_float(TOL), power, its, sweeps, _p(p.rep), _p(p.off), _p(p.kind)); return p.moved(D)
    def repair(s, p, c):
        """small steps until every use has a code again -> part, or None"""
        for r in range(16):
            bad = c.B >= NONE
            if not bad.any(): return p
            if r > 5: s.lost[bad] += 1
            p = s.fit(p, c, 8 if r < 6 else 12, its=3); s.look(p, c, np.where(bad, 3, 1), per=6)
        return None if (c.B >= NONE).any() else p
    def cycle(s, best, p, c):
        """one cycle from the part p with the codes c -> the best state so far, and the last one.  Uses without a code when the power rises count more from then on"""
        for r, power in enumerate(CYCLE):
            p = s.fit(p, c, power); s.look(p, c); v, ok = s.value(p, c); bad = c.B >= NONE
            if not ok and CYCLE[r + 1:r + 2] != [power]:
                s.need[bad] = np.minimum(s.need[bad] * 2, 1e4)
                if v - 25 * s.w[bad].sum() < best[0]:
                    d = c.copy(); q = s.repair(p, d)
                    if q: p, c = q, d; v, ok = s.value(p, c)
            if ok and v < best[0]: best = v, p, c.copy()
        return best, p, c
def index(): return {int(l): i for i, l in enumerate(LISTS)}
def cost(A, T, L, rank): return np.array([refbytes([a[j] if j < len(a) else 0 for j in range(16) if l >> j & 1] if l else [], t, 1 if rank.get(l, 0) < 128 else 2) for a, t, l in zip(A.tolist(), T.tolist(), L.tolist())], float)
def job(a):
    """trains a part -> outlines, codes, bytes before and after"""
    k, cycles = a; o, _, X, A, T, L = PARTS[k]; B = cost(A, T, L, index()); U, inv = np.unique(X, axis=0, return_inverse=True); inv = inv.ravel(); by = np.lexsort((B, inv)); i = by[np.unique(inv[by], return_index=True)[1]]
    j = Job(U, np.bincount(inv), LISTS); p = Part(o); c = Codes(A[i], T[i], L[i], B[i]); before = B.sum() + len(B) * slow(o) + partbytes(o); j.look(p, c); best = j.value(p, c)[0], p, c.copy(); idle = 0
    for _ in range(cycles):
        was = best[0]; best, p, c = j.cycle(best, p, c); idle = idle + 1 if was - best[0] < LEAST * was else 0
        if idle == 2: break
        p, c = best[1], best[2].copy()
    v, p, c = best; Z = c.A / p.P; E = np.abs(p.D[0] + np.maximum(Z, 0) @ p.D[1:1 + p.K] + np.maximum(-Z, 0) @ p.D[1 + p.K:] + np.tile(c.T, p.h) - U).max(); assert E <= TOL + 1e-6, (k, E)
    return p.o, c.A[inv], c.T[inv], np.where(c.A.any(1), c.L, 0)[inv], before, v
def train(cycles):
    keys = sorted(PARTS, key=lambda k: -len(PARTS[k][1]) * len(PARTS[k][0]["c"])); a = b = 0
    with pool() as p:
        for k, (o, A, T, L, x, y) in zip(keys, p.imap(job, [(k, cycles) for k in keys], 1)): a += x; b += y; PARTS[k] = o, *PARTS[k][1:3], A, T, L
    log(f"trained {len(keys)} parts: {a:.0f} -> {b:.0f} bytes, {b / a - 1:.2%}")

def offers(a): s, i, M, X, own = a; return prices(M, X, min(len(M), 8), own, LISTS)
def recode(a): o, X = a; A, T, L, B, _ = code(o, X, lists=LISTS, other=1e6); assert (B < NONE).all(); return A, T, np.where(A.any(1), L.astype(np.int64), 0)
def move():
    """each use takes the cheapest part of its structure"""
    S = collections.defaultdict(list); rank = index(); J = {}; go = {}; n = gone = 0; saved = 0.
    for k, (o, *_) in PARTS.items(): cs, p = standard(o); S[tuple(o["sigs"][i] for i in cs)].append((k, cs, p))
    for s, ks in S.items():
        if len(ks) > 1: J[s] = [dict(PARTS[k][0], sigs=list(s), **{z: PARTS[k][0][z][..., p] for z in ("c", "Dp", "Dn")}) for k, _, p in ks], np.concatenate([PARTS[k][2][:, p] for k, _, p in ks]), np.repeat(np.arange(len(ks)), [len(PARTS[k][1]) for k, *_ in ks])
    jobs = sorted(((s, i, M, X[i:i + 1500], own[i:i + 1500]) for s, (M, X, own) in J.items() for i in range(0, len(X), 1500)), key=lambda j: -len(j[2]) * len(j[3])); C = {s: np.empty((len(X), len(M)), np.float32) for s, (M, X, _) in J.items()}
    with pool() as p:
        for (s, i, *_), c in zip(jobs, p.imap(offers, jobs, 1)): C[s][i:i + len(c)] = c
    for s, (M, X, own) in J.items():
        ks = S[s]; c = C[s]; at = np.arange(len(X)); c[at, own] = np.concatenate([cost(*PARTS[k][3:], rank) for k, *_ in ks]); c += np.array([slow(o) for o in M], np.float32); pb = np.array([partbytes(o) for o in M]); on = np.array(keep(c, np.full(len(X), 1e6, np.float32), pb)); to = on[c[:, on].argmin(1)]; to = np.where(np.isin(own, on) & (c[at, own] <= c[at, to]), own, to)
        n += (to != own).sum(); gone += len(ks) - len(set(to.tolist())); saved += float((c[at, own] - c[at, to]).sum()) + pb[np.setdiff1d(np.arange(len(ks)), to)].sum(); who = [(w, tuple(js[i] for i in cs)) for (k, cs, _) in ks for *w, js in PARTS[k][1]]
        for q, (k, cs, p) in enumerate(ks):          # back to the order that the part has
            new = np.flatnonzero((to == q) & (own != q)); old = to[own == q] == q; back = np.argsort(p); o, w, X0, *code_ = PARTS.pop(k)
            if len(new) or old.any(): go[k] = o, [u for u, z in zip(w, old) if z] + [(*who[i][0], tuple(who[i][1][cs.index(j)] for j in range(len(cs)))) for i in new], np.concatenate([X0[old], X[new][:, back]]), [z[old] for z in code_], (M[q], X[new])
    ks = [k for k, v in go.items() if len(v[4][1])]          # with the points in the same order as for the prices, because rounding decides in some cases
    with pool() as p: N = dict(zip(ks, p.imap(recode, [go[k][4] for k in ks], 4)))
    for k, (o, w, X, old, _) in go.items(): PARTS[k] = o, w, X, *(map(np.concatenate, zip(old, N[k])) if k in N else old)
    log(f"{n} uses moved to another part, {gone} parts left out: {saved:.0f} bytes less")

def outlines(us, sigs, Q):
    """the contours of uses as rows, in the order of the part; each contour starts where it comes closest to what is drawn, Q"""
    n = len(us); Q = Q.reshape(n, 2, -1, 2); X = np.empty(Q.shape, np.int32)
    for i, (g, _, js) in enumerate(us):
        p = 0
        for j in js: S = prep(G[g][j])[1]; w = S.shape[1] // 2; S = np.stack([S[:, :w], S[:, w:]], 1); X[i, :, p:p + w] = np.rint(S[np.abs(S - Q[i, :, p:p + w]).max((1, 2, 3)).argmin()]); p += w
    return X.reshape(n, -1)
def load(a):
    """a part of the plan and its uses -> outlines, [(glyph, number of the reference, contours)], what the references have to draw, and their codes"""
    m, us = a; K = len(m[4]); o = dict(sigs=m[0], c=np.asarray(m[1], np.int64), Dp=np.asarray(m[2], np.int64), Dn=np.asarray(m[3], np.int64), P=list(m[4])); A = np.array([(list(u[3]) + [0] * K)[:K] for *_, u in us], np.int32); T = np.array([u[4] for *_, u in us], np.int32)
    Z = A / np.array(o["P"], float); who = [(g, i, tuple(u[0])) for g, i, u in us]; return o, who, outlines(who, o["sigs"], o["c"] + np.maximum(Z, 0) @ o["Dp"] + np.maximum(-Z, 0) @ o["Dn"] + np.tile(T, len(o["c"]) // 2)), A, T, np.array([u[2] for *_, u in us], np.int64)
def log(*a): print(f"[{time.time() - T0:4.0f} s]", *a, flush=True)
def pool(): return get_context("fork").Pool(int(os.environ.get("JOBS", 22)))
if __name__ == "__main__":
    T0 = time.time(); src, plan, dst = sys.argv[1:4]; G = pickle.load(open(src, "rb"))["glyphs"]; PL = pickle.load(open(plan, "rb")); LISTS = np.array(PL["lists"], np.uint64); M = PL["parts"]; by = collections.defaultdict(list)
    for g, us in PL["uses"].items():
        for i, u in enumerate(us): by[u[1]].append((g, i, u))
    keys = [k for k in by if len(M[k][4])]
    with pool() as p: PARTS = dict(zip(keys, p.imap(load, [(M[k], by[k]) for k in keys], 4)))
    for i, n in enumerate(CYCLES):
        if i: move()
        train(n)
    for k in keys: del M[k]
    for k, (o, who, _, A, T, L) in PARTS.items():
        M[k] = tuple(o[z] for z in ("sigs", "c", "Dp", "Dn", "P"))
        for (g, i, js), a, t, l in zip(who, A.tolist(), T.tolist(), L.tolist()): PL["uses"][g][i] = js, k, l, a, tuple(t)
    used = collections.Counter(u[2] for us in PL["uses"].values() for u in us if u[2]); PL["lists"] = [l for l, _ in used.most_common()]; pickle.dump(PL, open(dst, "wb"), 4)
