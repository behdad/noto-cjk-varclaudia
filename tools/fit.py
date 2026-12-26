"""Fit a low-dimensional integer model to every instance of a part.

An instance is the light+bold outline of a contour set.  Model: X = t + c + sum_j a_j/P_j * D_j, with
t the light/bold-common integer translation (VARC translate), a_j a small integer (the raw F2.14
axis value; the CFF2 region peaks at P_j/16384), c and D_j integer outlines.  Because light and bold are fitted
jointly, references need no variation data.  Axes are added greedily while they save bytes; instances
beyond the tolerance are refitted as separate clusters.
"""
import numpy as np, collections
from scipy.optimize import linear_sum_assignment
from fontTools.ttLib.tables.TupleVariation import TupleVariation

def svd(Y):
    """singular values and principal axes of the rows of Y.  LAPACK's quick method fails on very few matrices"""
    try: return np.linalg.svd(Y, full_matrices=False)[1:]
    except np.linalg.LinAlgError: v, V = np.linalg.eigh(Y.T @ Y); k = min(Y.shape); return np.sqrt(np.maximum(v[::-1][:k], 0)), V[:, ::-1][:, :k].T
def rot(sig):
    r = [sig[i:] + sig[:i] for i in range(len(sig))]; m = min(r)
    off = np.cumsum([0] + [1 if s == "l" else 3 for s in sig])
    return m, [int(off[i]) for i, x in enumerate(r) if x == m]

def prep(c):
    """contour -> canonical sig, stack over equivalent start points of (2n, 2) light+bold points"""
    m, offs = rot(c[0])
    return m, np.stack([np.concatenate([np.roll(c[1], -o, 0), np.roll(c[2], -o, 0)]) for o in offs]).astype(np.float32)

def align(insts):
    """insts: list of contour lists with equal signature multisets.
    returns sigs (canonical contour order), X (m, 4N) ints, and per instance (contour order, start offsets)"""
    P = [[prep(c) for c in i] for i in insts]
    order = sorted(set(s for s, _ in P[0])); m = len(P); cls = []
    for s in order: cls.append([np.stack([a for t, a in p if t == s]) for p in P])     # per inst (k, R, 2n, 2)
    pos = [[[j for j, (t, _) in enumerate(p) if t == s] for p in P] for s in order]
    lo = np.stack([np.min([a[0].min(0) for _, a in p], 0) for p in P]); hi = np.stack([np.max([a[0].max(0) for _, a in p], 0) for p in P])
    sz = np.maximum(hi - lo, 1); sz = np.maximum(sz, .25 * sz.max(1, keepdims=True)); mid = (lo + hi) / 2
    asp = np.log(sz[:, 0] / sz[:, 1]); med = int(np.argsort(asp)[m // 2])
    norm = [[(C[i] - mid[i]) / sz[i] for i in range(m)] for C in cls]
    ref = [N[med][:, 0] for N in norm]                                                 # (k, 2n, 2)
    for it in range(3 if m > 2 else 2):
        perm = []; new = [np.zeros((m,) + r.shape, np.float32) for r in ref]
        for i in range(m):
            pi = []
            for ci, N in enumerate(norm):
                d = ((N[i][:, :, None] - ref[ci][None, None]) ** 2).mean((3, 4))        # (k, R, k)
                b = d.argmin(1); d = d.min(1); r, c = linear_sum_assignment(d)
                o = np.empty(len(r), int); o[c] = r; rr = b[o, np.arange(len(r))]
                pi.append((o, rr)); new[ci][i] = N[i][o, rr]
            perm.append(pi)
        ref = [np.median(x, 0) for x in new]
    sigs = [s for ci, s in enumerate(order) for _ in range(len(ref[ci]))]; X = []; info = []
    for i in range(m):
        pts = [cls[ci][i][o, rr] for ci, (o, rr) in enumerate(perm[i])]
        L = np.concatenate([p[:, :p.shape[1] // 2].reshape(-1, 2) for p in pts]); H = np.concatenate([p[:, p.shape[1] // 2:].reshape(-1, 2) for p in pts])
        X.append(np.concatenate([L, H]).ravel())
        info.append(tuple(pos[ci][i][j] for ci, (o, rr) in enumerate(perm[i]) for j in o))
    return sigs, np.rint(np.array(X)).astype(np.int32), info

def nbytes(v):
    v = np.abs(v); return 1 + (v > 107) + (v > 1131)

class Coster:
    """approximate CFF2 bytes for outlines with contour signatures sigs"""
    def __init__(self, sigs):
        cur = 0; frm = []; to = []; drop = []; pen = 0; ops = 0; self.first = True
        for s in sigs:
            n = sum(1 if x == "l" else 3 for x in s); frm.append(pen); to.append(cur); drop.append(1); p = cur; ops += 1.2; k = 1
            for q, x in enumerate(s):
                last = q == len(s) - 1
                for j in range(1 if x == "l" else 3):
                    if last and x == "l": break
                    t = cur + (k % n); frm.append(p); to.append(t); drop.append(x == "l" or j != 1); p = t; k += 1
                ops += .5
            pen = p; cur += n
        self.f, self.t, self.d, self.ops, self.N = np.array(frm), np.array(to), np.array(drop, bool), ops, cur
    def __call__(self, c, D=None):
        """c: (4N,), D: (K, 4N)"""
        M = c[None] if D is None or not len(D) else np.concatenate([c[None], D])
        M = M.reshape(len(M), 2, self.N, 2); M = np.concatenate([M[:, 0], M[:, 1] - M[:, 0]])
        a = M[:, self.t] - M[:, self.f]; a[:, 0] = M[:, 0]
        b = nbytes(a).sum(0).astype(float); z = ~a.any(0); st = ~a[1:].any(0) if len(a) > 1 else z
        b = np.where(st, nbytes(a[0]), b); b[z & self.d[:, None]] = 0
        return float(b.sum() + self.ops * 1.6 + 2)
    def signed(self, c, Dp, Dn): return self(c, np.concatenate([Dp, Dn]) if len(Dp) else None)

def refcost(words, byts):
    """bytes of a reference, from its number of axis values alone: flags 1, glyph 2, axis list 1, one run for
    each size of value, translation 4.  Used while fitting; the choices are made with refbytes()."""
    return 1 + 2 + (1 if words + byts else 0) + (1 + 2 * words if words else 0) + (1 + byts if byts else 0) + 4

def refbytes(A, t=(1, 1), index=1):
    """the bytes of a reference in VARC, for its axis values, its translation, and the bytes of the index of its axis list"""
    return 7 - 2 * ((not t[0]) + (not t[1])) + (index + len(TupleVariation.compileDeltaValues_([int(a) for a in A], optimizeSize=True)) if len(A) else 0)

def proj(X):
    Q = X.reshape(len(X), -1, 2).astype(float); return (Q - Q.mean(1, keepdims=True)).reshape(len(X), -1)
def shift(R):
    """best common translation (midrange) and the resulting max error"""
    r = R.reshape(len(R), -1, 2); hi, lo = r.max(1), r.min(1); return (hi + lo) / 2, ((hi - lo) / 2).max(1)

class Model:
    """signed: axis j has two regions, (0,P,P) and (-P,-P,0), with outlines Dp[j], Dn[j]"""
    __slots__ = "sigs c Dp Dn P k A t err members save fixed".split()
    def predict(self, A, k):
        Z = np.where(np.arange(len(self.P)) < np.asarray(k)[:, None], A, 0) / np.array(self.P, float).reshape(1, -1)
        return self.c + np.maximum(Z, 0) @ self.Dp + np.maximum(-Z, 0) @ self.Dn

def encode(Y, Dp, Dn, P, final=False):
    """closed loop: every axis value is chosen against what the rounded earlier axes left over"""
    m, d = Y.shape; K = len(P); A = np.zeros((m, K), int); E = np.empty((m, K + 1)); R = Y.copy(); E[:, 0] = shift(R)[1]
    pj = lambda D: proj(D[None])[0]
    for j in range(K):
        q = []
        for D in (Dp[j], Dn[j]):
            v = pj(D); a = np.clip(np.rint(proj(R) @ v / max(v @ v, 1e-9) * P[j]), 0, P[j]); q.append(a)
        rp = R - q[0][:, None] / P[j] * Dp[j]; rn = R - q[1][:, None] / P[j] * Dn[j]
        up = (proj(rp) ** 2).sum(1) <= (proj(rn) ** 2).sum(1)
        A[:, j] = np.where(up, q[0], -q[1]); R = np.where(up[:, None], rp, rn); E[:, j + 1] = shift(R)[1]
    return A, E, R

def one(X, alt, cost, tol, kmax, w=None):
    """best single cluster.  w: per-column weight (tolerance of light / tolerance of that master)"""
    m, d = X.shape; w = np.ones(d) if w is None else w
    Xp = proj(X); rng = np.random.default_rng(0); F = np.ones(m, bool); tr = np.arange(m) if m <= 1200 else rng.choice(m, 1200, False)
    T = Xp[tr] * w; f = np.ones(len(tr), bool); kk = min(kmax, len(tr) - 1, d); 
    for it in range(4):
        mu = np.median(T[f], 0) if it == 0 else T[f].mean(0); Y = T[f] - mu; C = Y.T @ Y if len(Y) >= d else None
        if C is not None: l, V = np.linalg.eigh(C); V = V[:, ::-1][:, :kk].T; l = l[::-1]
        else: l, V = svd(Y); V = V[:kk]
        e = np.abs((T - mu) - ((T - mu) @ V[:12].T) @ V[:12]).max(1); g = e <= max(tol, 2.5 * np.median(e))
        if (g == f).all(): break
        f = g
    if f.sum() < 2: return None
    S = (T[f] - mu) @ V.T; r = np.abs(S).max(0); keep = r > .3; V, r = V[keep], r[keep]
    c = np.rint(mu / w); P = []; Dp = []; Dn = []
    for v, x in zip(V, r):
        q = x * np.abs(v).max(); p = 127 if q / 254 <= .3 * tol else 2047; P.append(p)
        Dp.append(np.rint(v * x / w)); Dn.append(np.rint(-v * x / w))
    Dp, Dn = np.array(Dp).reshape(-1, d), np.array(Dn).reshape(-1, d); Tr = X[tr][f].astype(float); Tr = proj(Tr)
    if len(P) and f.sum() >= 12:                               # refit the two half axes to the rounded values
        A, E, _ = encode(Tr - c, Dp, Dn, P); Z = A / np.array(P, float); W = np.concatenate([np.maximum(Z, 0), np.maximum(-Z, 0)], 1)
        lam = .05; G0 = np.concatenate([Dp, Dn]); r_ = proj(Tr - c - W @ G0); G1 = np.linalg.solve(W.T @ W + lam * np.eye(W.shape[1]), W.T @ r_)
        Dp, Dn = np.rint(G0 + G1)[:len(P)], np.rint(G0 + G1)[len(P):]
    A, E, _ = encode((Xp - c) , Dp, Dn, P) if (w == 1).all() else encodew(Xp - c, Dp, Dn, P, w)
    K = len(P); wd = np.cumsum([0] + [p > 127 for p in P]); ks = np.arange(K + 1); rc = np.array([refcost(a, k - a) for k, a in zip(ks, wd)])
    ok = E <= tol; first = np.where(ok.any(1), ok.argmax(1), K + 1); best = None
    rci = np.append(rc, 1e9)[first]; use = rci < alt; gain = np.where(use, alt - rci, 0)
    for k in range(K + 1):
        fx = cost.signed(c, Dp[:k], Dn[:k]) + 6; sv = gain[first <= k].sum() - fx
        if best is None or sv > best[0]: best = (sv, k, fx)
    sv, k, fx = best; mem = np.flatnonzero(use & (first <= k))
    if sv <= 0 or len(mem) < 2: return None
    o = Model(); o.c, o.Dp, o.Dn, o.P = c, Dp[:k], Dn[:k], P[:k]; o.members, o.k, o.A, o.save, o.fixed = mem, first[mem], A[mem, :k], float(sv), fx
    r = X[mem] - o.predict(o.A, o.k); o.t = np.rint(shift(r)[0]).astype(int)
    o.err = np.abs((r - np.tile(o.t, d // 2)) * w).max(1); return o

def encodew(Y, Dp, Dn, P, w):
    # weights are constant within a master, so translation is shared but errors are scaled
    m, d = Y.shape; K = len(P); A = np.zeros((m, K), int); E = np.empty((m, K + 1)); R = Y.copy()
    def er(R):
        r = (R).reshape(m, 2, -1, 2); ww = w[[0, d // 2]]; hi, lo = r.max(2), r.min(2)
        t = ((hi + lo) / 2 * ww[None, :, None] ** 2).sum(1) / (ww ** 2).sum()
        return (np.maximum(hi - t[:, None], t[:, None] - lo) * ww[None, :, None]).max((1, 2))
    E[:, 0] = er(R)
    for j in range(K):
        q = []
        for D in (Dp[j], Dn[j]):
            v = proj(D[None])[0] * w; a = np.clip(np.rint((proj(R) * w) @ v / max(v @ v, 1e-9) * P[j]), 0, P[j]); q.append(a)
        rp = R - q[0][:, None] / P[j] * Dp[j]; rn = R - q[1][:, None] / P[j] * Dn[j]
        up = ((proj(rp) * w) ** 2).sum(1) <= ((proj(rn) * w) ** 2).sum(1)
        A[:, j] = np.where(up, q[0], -q[1]); R = np.where(up[:, None], rp, rn); E[:, j + 1] = er(R)
    return A, E, R

def fit(sigs, X, alt, tol=2., kmax=24, maxclusters=10, tolH=None):
    cost = Coster(sigs); left = np.arange(len(X)); out = []; d = X.shape[1]
    w = np.ones(d); w[d // 2:] = tol / (tolH or tol)
    while len(left) >= 2 and len(out) < maxclusters:
        o = one(X[left], alt[left], cost, tol, kmax, w)
        if o is None: break
        o.sigs = sigs; o.members = left[o.members]; out.append(o); left = np.setdiff1d(left, o.members)
    return out

def assign(X, models, w, tol):
    """bytes and prefix length for every instance under every model"""
    Xp = proj(X); C = []; k_ = []
    for o in models:
        _, E, _ = encodew(Xp - o.c, o.Dp, o.Dn, o.P, w); K = len(o.P); wd = np.cumsum([0] + [p > 127 for p in o.P])
        rc = np.array([refcost(a, k - a) for k, a in zip(range(K + 1), wd)] + [1e9]); ok = E <= tol
        f = np.where(ok.any(1), ok.argmax(1), K + 1); C.append(rc[f]); k_.append(f)
    return np.array(C), np.array(k_)

def mixture(sigs, X, alt, tol, tolH, kmax, n, iters=3, seed=0):
    """n local models: clusters start from k-means on the leading scores, then each instance moves to its cheapest model"""
    from scipy.cluster.vq import kmeans2
    d = X.shape[1]; w = np.ones(d); w[d // 2:] = tol / tolH; cost = Coster(sigs); Y = proj(X) * w; Y = Y - np.median(Y, 0)
    s, V = svd(Y if len(Y) < 1500 else Y[np.random.default_rng(seed).choice(len(Y), 1500, False)])
    lab = kmeans2(Y @ V[:8].T, n, minit="++", seed=seed)[1] if n > 1 else np.zeros(len(X), int)
    best = None
    for it in range(iters):
        M = []
        for c in range(n):
            i = np.flatnonzero(lab == c)
            if len(i) > 2:
                o = one(X[i], alt[i], cost, tol, kmax, w)
                if o: o.sigs = sigs; M.append(o)
        if not M: return 0, [], None
        C, _ = assign(X, M, w, tol); sv = np.maximum(alt - C.min(0), 0).sum() - sum(o.fixed for o in M)
        if best is None or sv > best[0]: best = (float(sv), M, C.argmin(0))
        lab = C.argmin(0); 
    return best

def small(X, alt, cost, tol, kmax):
    """for few instances: one-sided axes (half the outline data), every instance uses all of them"""
    m, d = X.shape; Xp = proj(X); best = None; F = np.ones(m, bool)
    for it in range(3):
        mu = np.median(Xp[F], 0) if it == 0 else Xp[F].mean(0); l, V = svd(Xp[F] - mu)
        e = np.abs(Xp - mu - ((Xp - mu) @ V[:min(8, F.sum() // 2)].T) @ V[:min(8, F.sum() // 2)]).max(1); g = e <= max(tol, 3 * np.median(e))
        if (g == F).all() or g.sum() < 2: break
        F = g
    S = (Xp[F] - mu) @ V.T; lo, hi = S.min(0), S.max(0); Z = np.zeros
    for K in [k for k in (0, 1, 2, 3, 4, 6, 8, 11, 16) if k <= min(kmax, F.sum() - 1, len(V))]:
        c = np.rint(mu + lo[:K] @ V[:K]); Dp = np.rint(V[:K] * (hi - lo)[:K, None]); P = [127 if np.abs(D).max() / 254 <= .3 * tol else 2047 for D in Dp]
        A, E, R = encode(Xp - c, Dp, np.zeros_like(Dp), P); wd = sum(p > 127 for p in P); rc = refcost(wd, K - wd); inl = (E[:, -1] <= tol) & (alt > rc)
        fx = cost(c, Dp) + 6; sv = float((alt[inl] - rc).sum() - fx)
        if best is None or sv > best[0]: best = (sv, K, c, Dp, P, A, inl, fx)
    sv, K, c, Dp, P, A, inl, fx = best; mem = np.flatnonzero(inl)
    if sv <= 0 or len(mem) < 2: return None
    o = Model(); o.c, o.Dp, o.Dn, o.P, o.members, o.k, o.A, o.save, o.fixed = c, Dp, np.zeros_like(Dp), P, mem, np.full(len(mem), K), A[mem], sv, fx
    r = X[mem] - o.predict(o.A, o.k); o.t = np.rint(shift(r)[0]).astype(int); o.err = np.abs(r - np.tile(o.t, d // 2)).max(1); return o

def best1(X, alt, cost, tol, kmax):
    c = [one(X, alt, cost, tol, kmax)] if len(X) >= 8 else []
    if len(X) < 60: c.append(small(X, alt, cost, tol, kmax))
    c = [o for o in c if o]; return max(c, key=lambda o: o.save) if c else None

def fitall(sigs, X, alt, tol, kmax, maxclusters=6):
    cost = Coster(sigs); left = np.arange(len(X)); out = []
    while len(left) >= 2 and len(out) < maxclusters:
        o = best1(X[left], alt[left], cost, tol, kmax)
        if o is None: break
        o.sigs = sigs; o.members = left[o.members]; out.append(o); left = np.setdiff1d(left, o.members)
    return out

def minimax(X, o, A0, ks, tol, sweeps=14):
    """X: (m, d) ints; use the first ks axes of model o with the signs of A0.  Finds integer axis values and an
    integer translation that minimise the worst coordinate error (Lawson reweighting).  -> A, t, err"""
    m, d = X.shape; k = int(ks); P = np.array(o.P[:k], float); Y = X - o.c
    S = np.where(A0[:, :k] >= 0, 1, -1); B = np.where(S[:, :, None] > 0, (o.Dp[:k] / P[:, None])[None], (-o.Dn[:k] / P[:, None])[None]) if k else np.zeros((m, 0, d))
    B = B.astype(float); tx = np.zeros((2, d)); tx[0, 0::2] = 1; tx[1, 1::2] = 1
    def law(B, Y, n):
        q = B.shape[1]; W = np.ones((m, d)); be = np.full(m, 1e9); ba = np.zeros((m, q)); I = 1e-6 * np.eye(q)
        for _ in range(n):
            BW = B * W[:, None]; M = BW @ B.transpose(0, 2, 1); M += I * (np.trace(M, axis1=1, axis2=2)[:, None, None] / max(q, 1) + 1e-9)
            a = np.linalg.solve(M, (BW @ Y[:, :, None]))[:, :, 0]; r = np.abs(Y - (a[:, None] @ B)[:, 0]); e = r.max(1); g = e < be; be[g] = e[g]; ba[g] = a[g]
            W = W * (r + 1e-3); W /= W.mean(1, keepdims=True); W = np.maximum(W, 1e-5)
        return ba, be
    a, _ = law(np.concatenate([B, np.broadcast_to(tx, (m, 2, d))], 1), Y, sweeps); t = np.rint(a[:, k:]).astype(int); Y = Y - np.tile(t, d // 2)
    if not k: return np.zeros((m, 0), int), t, np.abs(Y).max(1)
    a, _ = law(B, Y, sweeps); lo, hi = np.where(S > 0, 0, -P), np.where(S > 0, P, 0); a = np.clip(a, lo, hi); q = np.rint(a)
    R = Y - (q[:, None] @ B)[:, 0]; e = np.abs(R).max(1)
    for j in list(range(k)) * 2:                     # integer polishing, one value at a time
        for s in (-1, 1):
            n = q[:, j] + s; R2 = R - s * B[:, j]; e2 = np.abs(R2).max(1); g = (e2 < e - 1e-9) & (n >= lo[:, j]) & (n <= hi[:, j]); q[g, j] = n[g]; R[g] = R2[g]; e[g] = e2[g]
    return q.astype(int), t, e

def tighten(X, o, A0, k0, tol):
    """shortest prefix of axes that keeps every coordinate within tol -> A (m, K), t, k (K+1 = impossible)"""
    m, K = len(X), len(o.P); A = np.zeros((m, K), int); T = np.zeros((m, 2), int); best = np.full(m, K + 1); one_sided = K and not o.Dn.any()
    cur = np.full(m, K) if one_sided else np.clip(k0, 0, K).copy(); act = np.arange(m); up = np.ones(m, bool)
    for _ in range(2 * K + 2):                       # go down while it fits, else up until it does
        if not len(act): break
        nxt = []
        for k in np.unique(cur[act]):
            for i in np.array_split(act[cur[act] == k], max(1, (cur[act] == k).sum() // 1500)):
                if not len(i): continue
                q, t, e = minimax(X[i], o, A0[i], k, tol); ok = e <= tol + 1e-6; g = i[ok]; b = i[~ok]
                A[g] = 0; A[g, :k] = q[ok]; T[g] = t[ok]; best[g] = k; up[g] = False
                if one_sided: continue
                if k and len(g): cur[g] = k - 1; nxt.append(g)
                b = b[(best[b] == K + 1)]; b = b[cur[b] < K]; cur[b] += 1; nxt.append(b)
        act = np.concatenate(nxt) if nxt else act[:0]
        # an instance that failed at k-1 after succeeding at k is finished
        act = act[(best[act] == K + 1) | (cur[act] < best[act])]
    return A, T, best

def reshape(X, o, tol, rounds=3, power=4, lam=.3):
    """alternate worst-point coding with refitting the outlines, weighting the coordinates that are close to the limit"""
    K = len(o.P); d = X.shape[1]; w1 = np.ones(d); P = np.array(o.P, float)
    A, E, _ = encodew(proj(X) - o.c, o.Dp, o.Dn, o.P, w1); ok = E <= tol; k0 = np.where(ok.any(1), ok.argmax(1), K); hist = []; best = None
    for it in range(rounds + 1):
        A2, T, k = tighten(X, o, A, k0, tol); fitk = np.minimum(k, K + 6); score = fitk.mean() if it >= 0 else 0; hist.append((round(float((k <= K).mean()), 3), round(float(k[k <= K].mean()), 2) if (k <= K).any() else None))
        if best is None or score < best[0]: best = (score, o.c.copy(), o.Dp.copy(), o.Dn.copy(), A2, T, k)
        if it == rounds: break
        # instances that do not fit yet are included with all axes when they are close
        bad = np.flatnonzero(k > K); Af, Tf = A2.copy(), T.copy()
        if len(bad): q, t, e = minimax(X[bad], o, A[bad], K, tol); g = e < 2.5 * tol; Af[bad[g]] = q[g]; Tf[bad[g]] = t[g]; keep = np.ones(len(X), bool); keep[bad[~g]] = False
        else: keep = np.ones(len(X), bool)
        Z = Af[keep] / P; W = np.concatenate([np.ones((keep.sum(), 1)), np.maximum(Z, 0), np.maximum(-Z, 0)], 1); Y = X[keep] - np.tile(Tf[keep], d // 2)
        D0 = np.concatenate([o.c[None], o.Dp, o.Dn]); R = Y - W @ D0; V = np.minimum(np.abs(R) / tol, 1.5) ** power + .05
        M = np.einsum("ia,id,ib->dab", W, V, W, optimize=True); M += lam * np.eye(M.shape[1]) * len(Y) * .001; b = np.einsum("ia,id,id->da", W, V, R, optimize=True)
        D1 = D0 + np.linalg.solve(M, b[:, :, None])[:, :, 0].T; D1 = np.rint(D1); D1[1 + K:][~o.Dn.any(1)] = 0
        o.c, o.Dp, o.Dn = D1[0], D1[1:1 + K], D1[1 + K:]; A = np.where(A2 != 0, A2, A) if False else encodew(proj(X) - o.c, o.Dp, o.Dn, o.P, w1)[0]; k0 = np.minimum(k, K)
    _, o.c, o.Dp, o.Dn, A2, T, k = best; return A2, T, k, hist

def finish(X, alt, models, tol, train=700, tries=3):
    """strict coding of every instance: per instance (cost, model or -1, k, A row, t)"""
    m, d = X.shape; w1 = np.ones(d); cost = None; n = len(models)
    def rcost(o):
        wd = np.cumsum([0] + [p > 127 for p in o.P]); return np.array([refcost(a, k - a) for k, a in zip(range(len(o.P) + 1), wd)] + [1e9])
    Xp = proj(X)
    if len(X) >= 40:
        for o in models:
            if not len(o.P) or not o.Dn.any() or o.members is None or len(o.members) < 40: continue
            i = o.members if len(o.members) <= train else np.random.default_rng(0).choice(o.members, train, False); old = (o.c, o.Dp, o.Dn); cost = cost or Coster(o.sigs); rc = rcost(o)
            def val(o, k): return np.maximum(alt[i] - rc[k], 0).sum() * len(o.members) / len(i) - cost.signed(o.c, o.Dp, o.Dn)
            A, E, _ = encodew(Xp[i] - o.c, o.Dp, o.Dn, o.P, w1); ok = E <= tol; v0 = val(o, tighten(X[i], o, A, np.where(ok.any(1), ok.argmax(1), len(o.P)), tol)[2])
            if val(o, reshape(X[i], o, tol, 2, 2)[2]) <= v0: o.c, o.Dp, o.Dn = old
            o.fixed = cost.signed(o.c, o.Dp, o.Dn) + 6
    C = alt.astype(float).copy(); I = np.full(m, -1); Ks = np.zeros(m, int); As = [()] * m; Ts = np.zeros((m, 2), int); est = []; enc = []
    for o in models:
        A, E, _ = encodew(Xp - o.c, o.Dp, o.Dn, o.P, w1); ok = E <= 1.15 * tol; K = len(o.P); f = np.where(ok.any(1), ok.argmax(1), K); rc = rcost(o)
        if K and not o.Dn.any(): f[:] = K
        est.append(np.where(E[:, -1] <= 2.5 * tol, rc[f] + 3 * np.maximum(E[:, -1] - tol, 0), 1e9)); enc.append((A, f, rc))
    if not n: return C, I, Ks, As, Ts
    rank = np.argsort(np.array(est), 0)
    for r in range(min(tries, n)):
        for q, o in enumerate(models):
            i = np.flatnonzero((rank[r] == q) & (est[q] < 1e8) & (est[q] - 4 < C))
            if not len(i): continue
            A, T, k = tighten(X[i], o, enc[q][0][i], enc[q][1][i], tol); c = enc[q][2][k].astype(float)
            for z in np.flatnonzero(c < 1e8): c[z] = refbytes(A[z, :k[z]], T[z])      # the estimate chose the candidates, the real bytes decide
            g = np.flatnonzero(c < C[i])
            for z in g: j = i[z]; C[j] = c[z]; I[j] = q; Ks[j] = k[z]; As[j] = A[z, :k[z]].tolist(); Ts[j] = T[z]
    return C, I, Ks, As, Ts
