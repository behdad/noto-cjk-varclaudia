"""Join strokes two by two; used by assign.py.

A part for two strokes saves the second reference, and often values that both have in common.  All strokes that parts of one or two contours draw may find
a new partner among the closest ones.  The parts for two contours that the decomposition has given compete with new ones, trained on such pairs, in one
matching per glyph, which is solved exactly (match() in coder.cc).  Parts that don't pay for themselves go."""
import collections, ctypes, functools, numpy as np
from multiprocessing import get_context
import parts
from fit import rot
from parts import *
NEAR, LEAST = 8, 400          # partners to try for each stroke, and pairs that a new part needs

def contour(c):
    """a contour in the form that standard() in assign.py gives those of a part -> kind, place, points"""
    m, offs = rot(c[0]); P = np.roll(np.stack(c[1:3]).round().astype(np.int32), -offs[0], 1); z = P[0]; r = max(turns(m), key=lambda r: z[r, 1] - .3 * z[r, 0]); w = np.ptp(z, 0); c = z.mean(0)
    return m, (0, -c[1] + .1 * c[0]) if w[0] >= w[1] else (1, c[0] - .1 * c[1]), np.roll(P, -r, 1)
def _near(a):
    """the strokes of one glyph, in the order that they have in a part -> pairs (a, b), a < b, and how far they are from each other"""
    g, js = a; C = {j: contour(G[g][j]) for j in js}; js = sorted(js, key=lambda j: (*C[j][:2], j)); n = len(js); lo, hi = (np.array([f(C[j][2][0], 0) for j in js]) for f in (np.min, np.max)); c = (lo + hi) / 2; d = lambda x: np.abs(x[:, None] - x[None])
    far = np.maximum(np.maximum(lo[:, None], lo[None]) - np.minimum(hi[:, None], hi[None]), 0).max(2) + .15 * d(c).sum(2) + .3 * np.minimum(d(lo), d(hi)).min(2); far[np.arange(n), np.arange(n)] = 1e9; ok = np.zeros((n, n), bool); k = min(NEAR, n - 1)
    if k: ok[np.arange(n)[:, None], np.argpartition(far, k - 1, 1)[:, :k]] = True
    i, j = np.nonzero(np.triu(ok | ok.T)); return g, js, [C[x][0] for x in js], [C[x][1][0] for x in js], [C[x][2] for x in js], i, j, far[i, j]
def rows(i): return np.concatenate([np.array([P[x] for x in A[i]]), np.array([P[x] for x in B[i]])], 2).reshape(len(i), -1).astype(np.int32)
def _train(a): s, i, depth = a; X = rows(i); alt = ONE[A[i]] + ONE[B[i]]; R = [fit(list(s), X[z], alt[z], 16, r) for z, r in leaves(list(s), X, alt, depth, np.arange(len(X)))[1]]; return s, [r[1] for r in R if r and len(r[1]["P"])]
def _price(a): s, i = a; M = [MODEL[q] for q in BY[s]]; C = prices(M, rows(i), 4, None, LISTS) + np.array([slow(o) for o in M], np.float32); r = np.argsort(C, 1)[:, :3]; return i, np.array(BY[s])[r], np.take_along_axis(C, r, 1)
def _again(a): q, i = a; return q, train(MODEL[q], rows(i), ONE[A[i]] + ONE[B[i]], 12, n=800, patience=5, lists=LISTS)[1]

def pairs(G_, PARTS, USES, lists, jobs, log, rounds=3):
    """change PARTS and USES -> contours that are left as outlines"""
    global G, LISTS, P, A, B, ONE, MODEL, BY; G, LISTS = G_, lists; pool = lambda: get_context("fork").Pool(jobs)
    single_ = [k for k, o in PARTS.items() if len(o["sigs"]) == 1]; two = [k for k, o in PARTS.items() if len(o["sigs"]) == 2]; by = collections.defaultdict(list); before = 0
    for k in single_ + two: [by[g].extend(js) for g, js in USES[k][0]]
    W = worth(G, [(g, j) for g, js in by.items() for j in js], [PARTS[k] for k in single_], LISTS, jobs)
    who = []; kind = []; wide = []; P = []; A = []; B = []; D = []; at = [0]; size = []
    with pool() as p:
        for g, js, k, w, c, i, j, d in p.imap(_near, sorted(by.items()), 100): n = len(who); who += [(g, x) for x in js]; kind += k; wide += w; P += c; A.append(i + n); B.append(j + n); D.append(d); at.append(at[-1] + len(i)); size.append(len(js))
    A, B, D = map(np.concatenate, (A, B, D)); start = np.repeat(np.cumsum([0] + size[:-1]), np.diff(at)); u, v = (A - start).astype(np.int32), (B - start).astype(np.int32); at, size = np.array(at, np.int32), np.array(size, np.int32); ONE = np.array([min(W[w][:2]) for w in who], np.float32)
    cand = collections.defaultdict(list); fine = collections.defaultdict(list)
    for e, (a, b) in enumerate(zip(A.tolist(), B.tolist())): cand[kind[a], kind[b]].append(e); fine[kind[a], kind[b], wide[a], wide[b]].append(e)
    MODEL = [PARTS[k] for k in two]; key = list(two); S = [tuple(o["sigs"]) for o in MODEL]; todo = []
    for (a, b, *_), e in fine.items():          # train new parts first on disjoint pairs that are close to each other
        used = set(); z = []
        for i in np.array(e)[np.argsort(D[e])].tolist():
            if A[i] not in used and B[i] not in used: used |= {A[i], B[i]}; z.append(i)
        if len(z) >= LEAST: todo.append(((a, b), np.array(z), 4 if len(z) > 2500 else 2))
    with pool() as p:
        for s, M in p.imap(_train, sorted(todo, key=lambda j: -len(j[1])), 1): MODEL += M; S += [s] * len(M); key += [None] * len(M)
    log(f"pairs: {len(who)} strokes cost {ONE.sum():.0f} bytes alone, {len(A)} pairs to try; {len(MODEL)} parts for them, {len(MODEL) - len(two)} of them new")
    lib = parts._lib; ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p); alive = np.ones(len(MODEL), bool)
    for r in range(rounds):
        BY = collections.defaultdict(list); [BY[S[q]].append(q) for q in np.flatnonzero(alive)]; Q = np.zeros((len(A), 3), int); C = np.full((len(A), 3), 1e6, np.float32)
        with pool() as p:
            for i, q, c in p.imap_unordered(_price, sorted(((s, np.array(cand[s][x:x + 2000])) for s in BY if s in cand for x in range(0, len(cand[s]), 2000)), key=lambda j: -len(j[1]) * len(BY[j[0]]))): Q[i, :q.shape[1]] = q; C[i, :c.shape[1]] = c
        pb = np.array([partbytes(o) for o in MODEL]); both = ONE[A] + ONE[B]
        for turn in range(40):          # the best pairs, and out with the parts that don't pay
            c = np.where(alive[Q], C, 1e6); o = c.argmin(1); m = np.arange(len(A)); q = Q[m, o]; gain = both - c[m, o]; z = np.flatnonzero(gain > .01); a = np.concatenate([[0], np.cumsum(gain > .01)])[at].astype(np.int32); pick = np.zeros(len(z), np.int8)
            lib.match(len(size), ptr(size), ptr(a), ptr(u[z]), ptr(v[z]), ptr(gain[z].astype(np.float32)), ptr(pick)); z = z[pick > 0]; s = np.bincount(q[z], gain[z], len(MODEL)); bad = alive & (s < pb * min(1, .4 + .2 * turn)); alive &= ~bad
            if turn > 3 and not bad.any(): break
        log(f"pairs, round {r + 1}: {len(z)} in {alive.sum()} parts save {gain[z].sum() - pb[alive].sum():.0f} bytes")
        if r == rounds - 1: break
        with pool() as p:
            for i, o in p.imap_unordered(_again, sorted(((i, z[q[z] == i]) for i in np.flatnonzero(alive).tolist()), key=lambda j: -len(j[1])), 1): MODEL[i] = o
    for k in two: del PARTS[k], USES[k]
    done = np.zeros(len(who), bool); done[A[z]] = done[B[z]] = True; n = 0
    for i in np.flatnonzero(alive).tolist():
        e = z[q[z] == i]
        if key[i] is None: key[i] = "pair", n; n += 1
        PARTS[key[i]] = MODEL[i]; USES[key[i]] = [(who[a][0], (who[a][1], who[b][1])) for a, b in zip(A[e], B[e])], rows(e), both[e]
    left = collections.defaultdict(list); loose = []
    for i in np.flatnonzero(~done).tolist(): a, b, q = W[who[i]]; (left[q] if q >= 0 and b < a else loose).append(who[i])
    for q, k in enumerate(single_):
        if left[q]: USES[k] = [(g, (j,)) for g, j in left[q]], single(G, left[q]), np.array([W[x][0] for x in left[q]], np.float32)
        else: del PARTS[k], USES[k]
    return loose
