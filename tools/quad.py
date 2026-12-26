"""Replace cubics by single quadratics where every use stays within the limit; GLYF can mix both.  Used by build.py.

A quadratic has one control point fewer, which also saves its deltas in all regions.  The best control point,
(3 (P1 + P2) - P0 - P3) / 4, is linear in the cubic's points, so it can be applied to each row of a part: the default
outline and the deltas.  Signatures then contain "q" as well: one off-curve and one on-curve point."""
import os, numpy as np
from multiprocessing import get_context
LEN = dict(l=1, q=2, c=3); t = np.linspace(0, 1, 33)[:, None]; B = np.hstack([(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3])

def fitted(S, R, orig, tol):
    """a control point for the quadratic that uses the error left in every case, or None.  R: the rows of the cubic's four
    points; orig: (cases, 4, 2).  In each case the limit allows a range of positions; look for integer rows within all,
    close to those of the usual formula: large deltas that nearly cancel take more bytes and lose precision in renderers."""
    u = t[1:-1, 0]; w = 2 * u * (1 - u); need = np.einsum("ti,cix->tcx", B[1:-1], orig) - ((1 - u) ** 2)[:, None, None] * (S @ R[:, 0]) - (u ** 2)[:, None, None] * (S @ R[:, 3])
    lo, hi = ((need - tol) / w[:, None, None]).max(0), ((need + tol) / w[:, None, None]).min(0)
    if (lo > hi).any(): return None
    out = np.zeros((len(R), 2), int); base = np.rint((3 * (R[:, 1] + R[:, 2]) - R[:, 0] - R[:, 3]) / 4); near = np.eye(len(R)) / 50
    for x in (0, 1):
        l, h = lo[:, x], hi[:, x]; mid = (l + h) / 2; half = np.maximum((h - l) / 2, 1e-3); W = np.ones(len(l)) / len(l); b = base[:, x]; mid = mid - S @ b
        for _ in range(40):
            a = np.sqrt(W) / half; q = np.rint(np.linalg.lstsq(np.vstack([S * a[:, None], near]), np.concatenate([mid * a, np.zeros(len(b))]), rcond=None)[0])
            for _ in range(3 * len(q)):            # rounding: move single rows while that lowers the worst case
                e = S @ q - mid; i = np.argmax(np.abs(e) / half); worst = abs(e[i]) / half[i]
                if worst <= 1: break
                T = np.abs(e[:, None] - np.sign(e[i]) * np.sign(S[i]) * S) / half[:, None]; j = np.argmin(T.max(0))
                if T[:, j].max() >= worst: break
                q[j] -= np.sign(e[i]) * np.sign(S[i, j])
            e = np.abs(S @ q - mid) / half
            if e.max() <= 1: out[:, x] = q + b; break
            if e.max() > 4: return None
            W *= np.maximum(e, 1e-3); W /= W.sum()
        else: return None
    return out

def mix(sigs, M, S, orig, tol, tangents):
    """M: (rows, points, 2) ints.  S: (cases, rows) the weight of every row in each case, a use of the part at one weight.
    orig: (cases, points, 2) what it should look like.  tangents: M's rows are the light outline and what bold adds, so the
    control point can also be put where the tangents meet, which keeps joins smooth."""
    out = []; keep = []; new = {}; o = 0; D = np.einsum("cr,rpx->cpx", S, M) - orig
    for s in sigs:
        n = sum(LEN[x] for x in s); r = ""; k = 1; keep.append(o)
        for x in s:
            if x == "l": r += x; keep.append(o + k % n) if k < n else None; k += 1; continue
            i = [o + k - 1, o + k, o + k + 1, o + (k + 2) % n]; R = M[:, i]; cand = []
            if tangents:
                Q = []
                for P in (R[0], R[0] + R[1]):
                    a, b = P[1] - P[0], P[2] - P[3]; det = a[0] * b[1] - a[1] * b[0]
                    if abs(det) < 1: break
                    e = P[3] - P[0]; u = (e[0] * b[1] - e[1] * b[0]) / det; v = (e[0] * a[1] - e[1] * a[0]) / det
                    if u <= 0 or v <= 0: break
                    Q.append(np.rint(P[0] + u * a))
                if len(Q) == 2: cand.append(np.array([Q[0], Q[1] - Q[0]]))
            cand.append(np.rint((3 * (R[:, 1] + R[:, 2]) - R[:, 0] - R[:, 3]) / 4))
            for Q in cand:
                C1, C2 = R[:, 0] + 2 * (Q - R[:, 0]) / 3, R[:, 3] + 2 * (Q - R[:, 3]) / 3; d = np.stack([D[:, i[0]], S @ C1 - orig[:, i[1]], S @ C2 - orig[:, i[2]], D[:, i[3]]], 1)
                if np.abs(np.einsum("ti,cix->tcx", B, d)).max() <= tol: r += "q"; new[o + k] = Q; keep.append(o + k); break
            else:
                Q = None if tangents else fitted(S, R, orig[:, i], tol)
                if Q is not None: r += "q"; new[o + k] = Q; keep.append(o + k)
                else: r += "c"; keep += [o + k, o + k + 1]
            if k + 2 < n: keep.append(o + k + 2)
            k += 3
        out.append(r); o += n
    N = np.array(M)
    for i, Q in new.items(): N[:, i] = Q
    return out, N[:, keep]

def turned(want, contours):
    """(cases, points, 2) of the original contours, rotated so that each best matches the part"""
    sig, X = want; out = np.empty_like(X)
    for u, (c, a) in enumerate(zip(contours, X.reshape(len(contours), 2, -1, 2))):
        s, P = c[0], np.stack(c[1:3]).astype(float); best = None; off = 0
        for r in range(len(s)):
            if s[r:] + s[:r] == sig: Y = np.roll(P, -off, 1); e = np.abs(Y - a).max(); best = min(best or (9e9,), (e, off))
            off += LEN[s[r]]
        assert best and best[0] < 2.05, (sig, s, best); out[2 * u:2 * u + 2] = np.roll(P, -best[1], 1)
    return out

def part(job):
    (sigs, M, keys), uses, tol = job; m = len(uses); A = np.zeros((m, 17)); T = np.array([u[3] for u in uses], float)
    for i, u in enumerate(uses): A[i, :u[1]] = u[2][:u[1]]
    S = np.ones((m, 2, len(M)))
    for r, k in enumerate(keys, 1):
        v = np.maximum(0, k[2] * A[:, k[0]]) / k[1] if len(k) >= 3 else np.ones(m); S[:, 0, r] = 0 if "w" in k else v; S[:, 1, r] = v
    S = S.reshape(2 * m, -1); X = np.einsum("cr,rpx->cpx", S, M) + np.repeat(T, 2, 0)[:, None]; o = 0; orig = []
    for q, s in enumerate(sigs): n = sum(LEN[x] for x in s); orig.append(turned((s, X[:, o:o + n]), [GL[u[0]][u[4][q]] for u in uses])); o += n
    return mix(sigs, M, S, np.concatenate(orig, 1) - np.repeat(T, 2, 0)[:, None], tol, False)
def own(job): (sigs, M, _), tol = job; S = np.array([[1, 0], [1, 1.]]); return mix(sigs, M, S, np.einsum("cr,rpx->cpx", S, M).astype(float), tol, True)

def convert(outlines, keys, uses, G, tol, owntol):
    """outlines: one (signatures, M, region ids) or None per glyph; uses: glyph -> [(original glyph, axes, values, translation, contours)] for parts"""
    global GL; GL = G; out = list(outlines); P = sorted((i for i in uses if "c" in "".join(out[i][0])), key=lambda i: -len(uses[i])); O = [i for i, x in enumerate(out) if x and i not in uses and "c" in "".join(x[0])]
    with get_context("fork").Pool(int(os.environ.get("JOBS", 12))) as p:
        for i, r in zip(P, p.imap(part, ((out[i][:2] + ([keys[k] for k in out[i][2]],), uses[i], tol) for i in P))): out[i] = r + (out[i][2],)
        for i, r in zip(O, p.imap(own, ((out[i], owntol) for i in O), 100)): out[i] = r + (out[i][2],)
    n = lambda L: sum(x[0].count("c") if isinstance(x[0], str) else "".join(x[0]).count("c") for x in L if x); print("cubics", n(outlines), "->", n(out), "in parts", n(outlines[i] for i in P), "->", n(out[i] for i in P), flush=True); return out
