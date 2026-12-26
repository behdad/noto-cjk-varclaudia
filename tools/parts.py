"""Parts for references that name only the axes they need: find the shortest code of each use, and fit the outlines to these codes.

A part is a dict: sigs, the signature of each contour; c, its average outline, all light points and then all bold ones; and for
every axis P, the raw value at which it is fully applied, with Dp and Dn, what it then adds in the two directions.
A use is the outline that a reference has to draw, as a row of the same coordinates; its code is a value per axis and a translation."""
import os, ctypes, numpy as np
import build
from fit import prep
LEN = dict(l=1, c=3); SCALES = 127, 512, 2047          # the values of P: every other one would add variation regions to the font
OTHER = .6          # while fitting, the expected price of an axis list that is not among the common ones
_lib = ctypes.CDLL(os.environ.get("CODER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../work/coder.so"))); _p = lambda a: None if a is None or not a.size else a.ctypes.data_as(ctypes.c_void_p)

def code(o, X, tol=2., width=1, lists=None, other=OTHER, nxt=False, warm=None):
    """the codes of the uses X -> values (m, K), translations (m, 2), axis lists as bits (m,), bytes (m,), worst error with all axes (m,).
    Bytes of 1e5 or more mean that no code keeps every coordinate within tol.  other: extra bytes for a list that is not in `lists`.
    nxt: also the real-valued fit (m, K + 2) with one value less than the code, or with all if there is no code, and its error.
    warm: axis sets of earlier codes to start from (m,), updated in place."""
    X = np.ascontiguousarray(X, np.int32); m, d = X.shape; K = len(o["P"]); i32 = lambda a: np.ascontiguousarray(a, np.int32); P = i32(o["P"]); A = np.zeros((m, max(K, 1)), np.int32); T = np.zeros((m, 2), np.int32); L = np.zeros(m, np.uint64); B = np.zeros(m, np.float32); E = np.zeros(m, np.float32)
    ls = np.ascontiguousarray([] if lists is None else lists, np.uint64); An = np.zeros((m, K + 2), np.float32) if nxt else None; En = np.zeros(m, np.float32) if nxt else None
    _lib.code(m, d, K, _p(X), _p(i32(o["c"])), _p(i32(o["Dp"]).reshape(-1)), _p(i32(o["Dn"]).reshape(-1)), _p(P), ctypes.c_double(tol), width, len(ls), _p(ls), ctypes.c_float(other), _p(A), _p(T), _p(L), _p(B), _p(E), _p(An), _p(En), _p(warm))
    r = (A[:, :K], T, L, B, E); return r + (An, En) if nxt else r
def cost(o, X, width=1, lists=None): A, T, L, B, E = code(o, X, width=width, lists=lists, other=OTHER if lists is None else 1e6); return A, T, B
def partbytes(o):
    """the CFF2 bytes of a part, with its offset and side bearings"""
    s, M, ids = build.component((o["sigs"], o["c"], o["Dp"], o["Dn"], o["P"]), build.Regions()); return len(build.charstring(s, M, 1)) + 7

def alone(contour):
    """the CFF2 bytes of a contour as part of its glyph's own outline, with the offset of the outline and the reference to it"""
    return len(build.charstring(*build.literal([contour])[:2], 0)) + 6.
def scale(q, step, fine): return SCALES[0] if q / SCALES[0] <= step else SCALES[1] if q / SCALES[1] <= fine else SCALES[2]
def rescale(o):
    """the same part with the next larger scales"""
    n = np.array([min(p for p in SCALES if p >= v) for v in o["P"]], int); f = (n / np.array(o["P"], float))[:, None]; return dict(o, c=np.asarray(o["c"], np.int64), Dp=np.rint(o["Dp"] * f).astype(np.int64), Dn=np.rint(o["Dn"] * f).astype(np.int64), P=n.tolist())

def core(Y, limit=None):
    """the uses that a few principal axes explain, without outliers -> (mean, axes, chosen)"""
    m = len(Y); F = np.ones(m, bool)
    for it in range(limit or 4):
        mu = np.median(Y[F], 0) if it == 0 else Y[F].mean(0); V = np.linalg.svd(Y[F] - mu, full_matrices=False)[2]; q = min(12, max(1, F.sum() // 2)); e = np.abs(Y - mu - (Y - mu) @ V[:q].T @ V[:q]).max(1); g = e <= max(2, 2.5 * np.median(e))
        if (g == F).all() or g.sum() < 3: break
        F = g
    return mu, V, F
def pca(sigs, X, free, step=2.4, two=True):
    """a first part from the principal axes.  free: leave the position to the translation; two: a separate outline for each direction of an axis"""
    m, d = X.shape; Y = X.reshape(m, -1, 2).astype(float); Y = (Y - Y.mean(1, keepdims=True) if free else Y).reshape(m, -1); mu, V, F = core(Y); S = (Y[F] - mu) @ V.T; r = np.abs(S).max(0); k = min(build.NAX, int((r > .5).sum()), len(V), max(1, F.sum() - 1)); Dp = []; Dn = []; P = []; c = mu.copy()
    for v, s in zip(V[:k], S.T[:k]):
        if two: hi, lo = max(s.max(), 0), min(s.min(), 0)
        else: c = c + v * s.min(); hi, lo = s.max() - s.min(), 0
        q = max(hi, -lo) * np.abs(v).max(); P.append(scale(q, step, .6 * step)); Dp.append(np.rint(v * hi)); Dn.append(np.rint(v * lo))
    return dict(sigs=sigs, c=np.rint(c).astype(np.int64), Dp=np.array(Dp).reshape(-1, d).astype(np.int64), Dn=np.array(Dn).reshape(-1, d).astype(np.int64), P=P)
def coarse(sigs, X, step=3.7):
    """the same with the position in the axes, so that one byte can stand for a translation, in steps of almost 4 units"""
    m, d = X.shape; Y = X.astype(float); mu, V, F = core(Y, 3); S = (Y[F] - mu) @ V.T; r = np.abs(S).max(0) * np.abs(V).max(1); k = min(build.NAX, int((r > .5).sum()), len(V), max(1, F.sum() - 1)); V = V[:k]
    S = np.linalg.lstsq(V.T, (Y[F] - mu).T, rcond=None)[0].T; c = mu.copy(); D = []; P = []
    for v, s in zip(V, S.T): hi, lo = s.max(), s.min(); c = c + v * (hi + lo) / 2; h = (hi - lo) / 2; q = h * np.abs(v).max(); P.append(scale(q, step, 1)); D.append(np.rint(v * h))
    D = np.array(D).reshape(-1, d).astype(np.int64); return dict(sigs=sigs, c=np.rint(c).astype(np.int64), Dp=D, Dn=-D, P=P)

def update(o, X, A, T, tol=2.):
    """refit all outlines to the codes, with more weight on the coordinates close to the limit"""
    d = X.shape[1]; K = len(o["P"]); Z = A / np.array(o["P"], float); W = np.concatenate([np.ones((len(A), 1)), np.maximum(Z, 0), np.maximum(-Z, 0)], 1); D = np.concatenate([o["c"][None], o["Dp"], o["Dn"]]).astype(float); on = D.any(1); on[0] = True
    R = X - np.tile(T, d // 2) - W @ D; V = np.minimum(np.abs(R) / tol, 1.5) ** 4 + .05; W = W[:, on]; M = np.einsum("ia,id,ib->dab", W, V, W, optimize=True); M += .0003 * np.eye(M.shape[1]) * len(X); b = np.einsum("ia,id,id->da", W, V, R, optimize=True)
    D[on] = np.rint(D[on] + np.linalg.solve(M, b[:, :, None])[:, :, 0].T); D = D.astype(np.int64); return dict(o, c=D[0], Dp=D[1:1 + K], Dn=D[1 + K:])
def sharpen(o, X, A, T):
    """refit one direction of an axis at a time, together with the (real) values of the uses that need it, as in K-SVD"""
    P = np.array(o["P"], float); d = X.shape[1]; Z = A / P; D = {1: o["Dp"].astype(float), -1: o["Dn"].astype(float)}; R = X - np.tile(T, d // 2) - o["c"] - np.maximum(Z, 0) @ D[1] - np.maximum(-Z, 0) @ D[-1]
    for j in range(len(P)):
        for s in (1, -1):
            u = np.flatnonzero(Z[:, j] * s > 0)
            if len(u) < 4: continue
            z = np.abs(Z[u, j]); E = R[u] + z[:, None] * D[s][j]; n = E.T @ z / (z @ z); q = n @ n
            if q < 1: continue
            y = np.clip(E @ n / q, 0, 1); n = E.T @ y / max(y @ y, 1e-9); R[u] = E - y[:, None] * n; D[s][j] = n; Z[u, j] = y * s
    return dict(o, Dp=np.rint(D[1]).astype(np.int64), Dn=np.rint(D[-1]).astype(np.int64))
def train(o, X, alt, rounds, n=600, full=4, patience=99, lists=None):
    """alternate coding and refitting -> (bytes of the part and all its uses, estimated from a sample of n; part).  Every `full`-th round codes from
    scratch, the others start from the last codes.  Uses that almost fit take part with the best fit of all axes.  alt: price of a use without a code;
    lists: the axis lists, if they are already chosen"""
    i = np.arange(len(X)) if len(X) <= n else np.random.default_rng(0).choice(len(X), n, False); f = len(X) / len(i); Xs, al = X[i], alt[i]; best = None; K = len(o["P"]); S = np.zeros(len(i), np.uint64); since = 0
    for it in range(rounds + 1):
        if it % full == 0 or it == rounds: S[:] = 0
        A, T, L, B, E, An, En = code(o, Xs, lists=lists, other=OTHER if lists is None else 1e6, nxt=True, warm=S); v = np.minimum(B, al).sum() * f + partbytes(o); ok = B < 1e5; since += 1
        if best is None or v < best[0]: since = 0 if best is None or v < best[0] * .999 else since; best = (v, o)
        if it == rounds or since > patience: break
        g = ~ok & (En < 2.7); A, T = A.astype(float), T.astype(float); A[g] = An[g][:, :K]; T[g] = An[g][:, K:]; u = ok | g
        if u.sum() < 3: break
        o = sharpen(update(o, Xs[u], A[u], T[u]), Xs[u], A[u], T[u])
    return best
def prune(o, X, alt, n, tries=10):
    """leave out axes, or single directions of them, while that saves bytes"""
    i = np.arange(len(X)) if len(X) <= n else np.random.default_rng(3).choice(len(X), n, False); f = len(X) / len(i)
    def value(o): A, T, B = cost(o, X[i]); return np.minimum(B, alt[i]).sum() * f + partbytes(o), A, B
    v, A, B = value(o)
    while len(o["P"]) > 1 and tries > 0:
        ok = B < alt[i]; K = len(o["P"]); full = partbytes(o); cand = []
        for j in range(K):
            for side in (0, 1, 2):          # both directions, only the positive one, only the negative one
                D = [z for z in ("Dp", "Dn") if (side == 0 or z == ("Dp" if side == 1 else "Dn")) and o[z][j].any()]
                if not D or (side and not o["Dn" if side == 1 else "Dp"][j].any()): continue
                hit = (A[ok, j] != 0).sum() if side == 0 else (A[ok, j] > 0).sum() if side == 1 else (A[ok, j] < 0).sum(); cand.append((len(D) * full / max(1, sum(o[z].any(1).sum() for z in ("Dp", "Dn")) + 1) - .8 * hit * f, j, side))
        cand.sort(reverse=True); done = True
        for s, j, side in cand[:2]:
            if s < -.15 * full / K: break
            q = dict(o, P=list(o["P"]))
            if side == 0: q["Dp"] = np.delete(o["Dp"], j, 0); q["Dn"] = np.delete(o["Dn"], j, 0); del q["P"][j]
            else: D = "Dp" if side == 1 else "Dn"; q[D] = o[D].copy(); q[D][j] = 0
            v2, A2, B2 = value(q); tries -= 1
            if v2 < v: o, v, A, B = q, v2, A2, B2; done = False; break
        if done: break
    return v, o

def halves(X):
    """two clusters by k-means on the leading scores, with the position -> mask, or None"""
    Y = X.astype(float); Y = Y - Y.mean(0); q = Y if len(Y) < 1500 else Y[np.random.default_rng(0).choice(len(Y), 1500, False)]; V = np.linalg.svd(q, full_matrices=False)[2]; Z = Y @ V[:8].T; lab = Z[:, 0] > np.median(Z[:, 0])
    for _ in range(12):
        if lab.all() or not lab.any(): return None
        C = np.stack([Z[~lab].mean(0), Z[lab].mean(0)]); n = ((Z - C[1]) ** 2).sum(1) < ((Z - C[0]) ** 2).sum(1)
        if (n == lab).all(): break
        lab = n
    return lab
def quick(s, X, alt, old=None):
    """short training from several starts -> [(bytes, part)], best first"""
    st = [pca(s, X, False), coarse(s, X)] + ([old] if old is not None else [])
    if len(X) < 60: st += [pca(s, X, False, two=False), pca(s, X, True, two=False)]
    elif len(s) > 1: st.append(pca(s, X, True))
    return sorted((train(q, X, alt, 4, n=300, full=2) for q in st if len(q["P"])), key=lambda r: r[0])
def leaves(s, X, alt, depth, i, old=None):
    """split the uses in two as long as quick fits of the halves take fewer bytes -> (bytes, [(uses, quick fits)])"""
    R = quick(s, X[i], alt[i], old); v = R[0][0] if R else alt[i].sum()
    if depth and len(i) >= (400 if len(s) > 1 else 600):
        lab = halves(X[i])
        if lab is not None and min(lab.sum(), (~lab).sum()) >= 150:
            a, b = leaves(s, X, alt, depth - 1, i[lab]), leaves(s, X, alt, depth - 1, i[~lab])
            if a[0] + b[0] < v: return a[0] + b[0], a[1] + b[1]
    return v, [(i, R)]
def fit(s, X, alt, rounds=24, R=None):
    """the best part for all these uses -> (bytes, part), or None"""
    R = R or quick(s, X, alt); one = len(s) == 1; n = 1000 if one else 500
    if not R: return None
    v, o = min((train(o, X, alt, rounds if q == 0 else rounds // 2, n=n, patience=7) for q, (_, o) in enumerate(R[:1 if one else 2])), key=lambda r: r[0]); v, o = prune(o, X, alt, min(n, 600)); return train(o, X, alt, 6, n=n) if len(o["P"]) else (v, o)

def turns(s): return [sum(LEN[x] for x in s[:r]) for r in range(len(s)) if s[r:] + s[:r] == s]
def single(G, items):
    """contours (glyph, index) as rows of light and bold points, all started at the same corner"""
    out = []
    for g, j in items: P = prep(G[g][j])[1]; b = P[:, 0] - P[0].min(0); out.append(P[np.argmin(b[:, 0] - b[:, 1])])
    return np.rint(np.array(out)).astype(np.int32).reshape(len(items), -1)
def near(M, X):
    """squared residual of every use under every part, by least squares with the mean of both directions of each axis"""
    d = X.shape[1]; W = np.empty((len(X), len(M)), np.float32); X = X.astype(np.float32)
    for q, o in enumerate(M): B = [(a - b) / 2 for a, b in zip(o["Dp"].astype(float), o["Dn"])] + [np.tile([1., 0], d // 2), np.tile([0, 1.], d // 2)]; Q = np.linalg.qr(np.array(B, float).T)[0].astype(np.float32); Y = X - o["c"].astype(np.float32); Y = Y - (Y @ Q) @ Q.T; W[:, q] = (Y ** 2).sum(1)
    return W
def prices(M, X, top, own=None, lists=None):
    """bytes of every use under its `top` nearest parts and the one it has now (own, -1: none); 1e6 elsewhere"""
    m = len(X); W = near(M, X); C = np.full((m, len(M)), 1e6, np.float32)
    if own is not None: z = own >= 0; W[np.arange(m)[z], own[z]] = -1
    rk = np.argsort(W, 1)[:, :top]
    for q, o in enumerate(M):
        i = np.flatnonzero((rk == q).any(1)); i = i[W[i, q] < 4. * X.shape[1]]          # 2 units off everywhere is hopeless
        if len(i): C[i, q] = cost(o, X[i], 1, lists)[2]
    return C
def keep(C, alt, pb):
    """which parts to keep: drop one after the other while that saves bytes.  C: bytes, uses x parts; alt: price of each use without a part; pb: bytes of the parts"""
    on = list(range(C.shape[1]))
    while on:
        Z = np.concatenate([C[:, on], alt[:, None]], 1); s = np.partition(Z, 1, 1); loss = np.bincount(Z.argmin(1), s[:, 1] - s[:, 0], len(on) + 1)[:len(on)] - pb[on]; j = loss.argmin()
        if loss[j] >= 0: break
        on.pop(j)
    return on
