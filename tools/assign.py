"""Decide which part draws what, and code every reference.

Any use may take any part of the same structure, and any single contour any part for that kind of contour.  Straight bars of a glyph are joined two by two
where a part for the pair saves bytes.  Parts that then don't pay for themselves are left out.  Once the axis lists are chosen, the parts are trained again
with the true price of each reference, and the uses are given out again.
usage: assign.py GLYPHS.pkl REFIT.pkl PLAN.pkl     JOBS: number of processes"""
import os, pickle, sys, time, collections, functools, numpy as np
import build
from fit import refbytes, rot
from parts import *
from multiprocessing import get_context
NAX = build.NAX; ALL = 1 << NAX; POP = np.array([bin(i).count("1") for i in range(ALL)], np.int64); BAR = "llll"
LISTS = None          # the axis lists, once they are chosen
def pool(): return get_context("fork").Pool(int(os.environ.get("JOBS", 22)))
def log(*a): print(f"[{time.time() - T0:4.0f} s]", *a, flush=True)

# Sharing.
def standard(o):
    """a part's contours by kind and place, and each from its highest point -> order of the contours, order of the coordinates"""
    N = len(o["c"]) // 4; L = np.asarray(o["c"], float)[:2 * N].reshape(N, 2); p = 0; it = []
    for q, s in enumerate(o["sigs"]):
        n = sum(LEN[x] for x in s); z = L[p:p + n]; r = max(turns(s), key=lambda r: z[r, 1] - .3 * z[r, 0]); w = np.ptp(z, 0); m = z.mean(0); it.append((s, (0, -m[1] + .1 * m[0]) if w[0] >= w[1] else (1, m[0] - .1 * m[1]), q, p + (np.arange(n) + r) % n)); p += n
    it.sort(key=lambda z: z[:3]); i = np.concatenate([z[3] for z in it]); i = np.concatenate([i, i + N]); return [z[2] for z in it], np.stack([2 * i, 2 * i + 1], 1).ravel()
def shared(a):
    """one structure: parts M, uses X, what each use costs without a part, the part it has now -> parts to keep, part of each use or -1, bytes before and after"""
    s, M, X, alt, own = a; C = prices(M, X, 1 if len(M) == 1 else 5 if len(M[0]["sigs"]) == 1 else 6, own, LISTS); pb = np.array([partbytes(o) for o in M], float); on = keep(C, alt, pb); I = np.full(len(X), -1); m = np.arange(len(X))
    if on: b = C[:, on].argmin(1); I = np.where(C[m, np.array(on)[b]] < alt, np.array(on)[b], -1)
    return s, on, I, np.where(own >= 0, C[m, own], alt).clip(max=1e3).sum() + pb.sum(), np.where(I >= 0, C[m, I], alt).sum() + pb[on].sum()
def literal(g, j): return alone(G[g][j])
def share(what, jobs, who):
    """jobs: structure -> (keys, parts, uses, prices without a part, present parts); who: structure -> [(glyph, contours)] -> contours left without a part"""
    a = b = n = 0; loose = []
    with pool() as p:
        for s, on, I, x, y in p.imap(shared, sorted(((s, *j[1:]) for s, j in jobs.items()), key=lambda j: -len(j[2])), 1):
            a += x; b += y; n += len(on); ks, M, X, alt, _ = jobs[s]; loose += [(who[s][i][0], j) for i in np.flatnonzero(I < 0) for j in who[s][i][1]]
            for k in ks: del PARTS[k], USES[k]
            for q in on: i = np.flatnonzero(I == q); PARTS[ks[q]] = M[q]; USES[ks[q]] = [who[s][z] for z in i], X[i], alt[i]
    log(f"{what}: {sum(len(j[0]) for j in jobs.values())} -> {n} parts, {a:.0f} -> {b:.0f} bytes, {len(loose)} contours left"); return loose
def shareall(loose):
    """loose: contours without a part -> those that stay without"""
    by = collections.defaultdict(list); jobs = {}; who = {}          # parts of several contours, by the kinds of their contours
    for k, o in PARTS.items():
        if len(o["sigs"]) > 1: by[tuple(sorted(o["sigs"]))].append(k)
    for s, ks in by.items():
        M = []; X = []; alt = []; own = []; who[s] = []
        for q, k in enumerate(ks): o = PARTS[k]; cs, p = standard(o); w, x, al = USES[k]; M.append(dict(sigs=[o["sigs"][i] for i in cs], c=o["c"][p], Dp=o["Dp"][:, p], Dn=o["Dn"][:, p], P=o["P"])); X.append(x[:, p]); alt.append(al); own += [q] * len(w); who[s] += [(g, tuple(js[i] for i in cs)) for g, js in w]
        jobs[s] = ks, M, np.concatenate(X), np.concatenate(alt), np.array(own)
    loose = loose + share("parts of several contours", jobs, who); by.clear(); jobs = {}; who = {}; free = collections.defaultdict(list); kind = functools.lru_cache(None)(lambda s: rot(s)[0])
    for k, o in PARTS.items():          # parts of one contour, by its kind
        if len(o["sigs"]) == 1: by[o["sigs"][0]].append(k)
    for g, j in loose: free[kind(G[g][j][0])].append((g, j))
    for s, ks in by.items(): f = free.pop(s, []); who[s] = [w for k in ks for w in USES[k][0]] + [(g, (j,)) for g, j in f]; jobs[s] = [ks, [PARTS[k] for k in ks], np.concatenate([USES[k][1] for k in ks] + ([single(G, f)] if f else [])), None, np.array([q for q, k in enumerate(ks) for _ in USES[k][0]] + [-1] * len(f))]
    with pool() as p: v = iter(p.starmap(literal, [(g, js[0]) for s in jobs for g, js in who[s]], 2000))
    for s in jobs: jobs[s][3] = np.array([next(v) for _ in who[s]], np.float32)
    return share("parts of one contour", jobs, who) + [w for f in free.values() for w in f]

# Pairs of straight bars.
def join(a, b): h = len(a) // 2; return np.concatenate([a[:h], b[:h], a[h:], b[h:]])
def place(x): L = x[:8].reshape(4, 2); w, h = np.ptp(L, 0); c = L.mean(0); return (0, -c[1], c[0]) if w >= h else (1, c[0], -c[1])
def match(n, gain):
    """the best set of disjoint pairs {(i, j): gain}, i < j; greedy for more than 13 bars"""
    if n > 13:
        used = set(); out = []
        for i, j in sorted(gain, key=gain.get, reverse=True):
            if not used & {i, j}: used |= {i, j}; out.append((i, j))
        return out
    @functools.lru_cache(None)
    def go(i, used):          # used: bit 0 is bar i
        if i == n: return 0., ()
        best = go(i + 1, used >> 1)
        for j in range(i + 1, n) if not used & 1 else ():
            if (i, j) in gain and not used >> (j - i) & 1: v, p = go(i + 1, (used | 1 << (j - i)) >> 1); best = max(best, (v + gain[i, j], p + ((i, j),)))
        return best
    return go(0, 0)[1]
def groups(a): k, X, alt = a; return k, [i for i, _ in leaves([BAR] * 2, X, alt, 4, np.arange(len(X)))[1]]
def newpart(a): k, X, alt = a; r = fit([BAR] * 2, X, alt, 16); return k, r[1] if r and len(r[1]["P"]) and r[0] < alt.sum() else None
def again(a): k, o, X, alt = a; return k, train(o, X, alt, 12, n=500, patience=5)[1]
def cheapest(a): at, M, X, alt = a; C = prices(M, X, 4); q = C.argmin(1); c = C.min(1); return at, np.where(c < alt, q, -1), c
def pairs(rounds=3):
    keys = [k for k, o in PARTS.items() if o["sigs"] == [BAR]]; B = collections.defaultdict(list); W = collections.defaultdict(lambda: ([], [], [])); M = collections.defaultdict(list); first = {}
    for k in keys:
        for (g, js), x, b in zip(*USES[k][:2], cost(PARTS[k], USES[k][1])[2].clip(max=45).tolist()): B[g].append((place(x), js[0], x, b, k))
    for g, v in B.items():          # all pairs of a glyph; two bars of the same direction in reading order, a horizontal bar before a vertical one
        v.sort(key=lambda z: z[:2])
        for i in range(len(v)):
            for j in range(i + 1, len(v)): w, x, alt = W[v[i][0][0], v[j][0][0]]; w.append((g, i, j)); x.append(join(v[i][2], v[j][2])); alt.append(v[i][3] + v[j][3])
    for k, (w, x, alt) in W.items(): W[k] = w, np.array(x, np.int32), np.array(alt, np.float32)
    for k, (w, X, alt) in W.items():          # train first on disjoint pairs that are close to each other or aligned
        L = X.reshape(len(X), 2, 2, 4, 2)[:, 0]; lo, hi = L.min(2), L.max(2); far = np.maximum(lo.max(1) - hi.min(1), 0).max(1) + .15 * np.abs(np.diff(L.mean(2), axis=1)[:, 0]).sum(1) + .3 * np.minimum(np.abs(lo[:, 0] - lo[:, 1]), np.abs(hi[:, 0] - hi[:, 1])).min(1); used = set(); i = []
        for z in np.argsort(far):
            g, a, b = w[z]
            if (g, a) not in used and (g, b) not in used: used |= {(g, a), (g, b)}; i.append(z)
        first[k] = X[i], alt[i]
    with pool() as p:
        cl = [(k, first[k][0][i], first[k][1][i]) for k, c in p.imap(groups, [(k, *v) for k, v in first.items()]) for i in c]
        for k, o in p.imap(newpart, cl, 1): M[k] += [o] if o else []
    for r in range(rounds):
        gain = collections.defaultdict(dict); at = {}; use = collections.defaultdict(list)
        with pool() as p:
            for (k, lo), Q, C in p.imap(cheapest, [((k, lo), M[k], W[k][1][lo:lo + 4000], W[k][2][lo:lo + 4000]) for k in M if M[k] for lo in range(0, len(W[k][0]), 4000)], 1):
                for z in np.flatnonzero(Q >= 0): g, i, j = W[k][0][lo + z]; gain[g][i, j] = float(W[k][2][lo + z] - C[z]); at[g, i, j] = (k, int(Q[z])), lo + z
        for g, e in gain.items():
            for ij in match(len(B[g]), e): kq, z = at[(g, *ij)]; use[kq].append((z, e[ij]))
        use = {kq: u for kq, u in use.items() if sum(s for _, s in u) > partbytes(M[kq[0]][kq[1]])}; saved = sum(s for u in use.values() for _, s in u) - sum(partbytes(M[k][q]) for k, q in use); log(f"pairs of bars, round {r + 1}: {sum(map(len, use.values()))} in {len(use)} parts save {saved:.0f} bytes")
        if r == rounds - 1: break
        N = collections.defaultdict(list)
        with pool() as p:
            for k, o in p.imap(again, [(k, M[k][q], *(W[k][x][[z for z, _ in u]] for x in (1, 2))) for (k, q), u in use.items()], 1): N[k].append(o)
        M = N
    gone = collections.defaultdict(set)
    for (k, q), u in use.items():
        w, X, _ = W[k]; z = [a for a, _ in u]; key = ("pair", *k), q; PARTS[key] = M[k][q]; USES[key] = [(w[a][0], tuple(B[w[a][0]][i][1] for i in w[a][1:])) for a in z], X[z], W[k][2][z]
        for a in z:
            for i in w[a][1:]: b = B[w[a][0]][i]; gone[b[4]].add((w[a][0], b[1]))
    for k in keys:
        i = [i for i, (g, js) in enumerate(USES[k][0]) if (g, js[0]) not in gone[k]]; USES[k] = [USES[k][0][a] for a in i], USES[k][1][i], USES[k][2][i]
        if not i: del PARTS[k], USES[k]

# Axis lists and final codes.
def bits(A): return ((A != 0) << np.arange(A.shape[1])).sum(1)
def first(k):
    """the shortest codes when any axis list is free, and the axes in a common order: those with two-byte values first, then by use"""
    o = PARTS[k]; X = USES[k][1]; A, T, _, B, _ = code(o, X, other=0); z = np.flatnonzero(B > 1e5)
    if len(z) and LISTS: A[z], T[z], B[z] = cost(o, X[z], 1, LISTS)          # as when it was given out
    assert (B < 1e5).all(), k; p = np.lexsort((-(A != 0).sum(0), -((np.abs(A) > 127).sum(0) > .15 * len(A)).astype(int))); o = dict(o, Dp=o["Dp"][p], Dn=o["Dn"][p], P=[o["P"][i] for i in p]); return k, o, A[:, p], T
def retrain(k): o = PARTS[k]; _, X, alt = USES[k]; return k, train(o, X, np.minimum(alt, 60), 12, n=1000, lists=LISTS)[1]
def each(f, chunk=4):
    with pool() as p: return {k: r for k, *r in p.imap(f, sorted(PARTS, key=lambda k: -len(USES[k][0])), chunk)}
def chooselists():
    global LISTS, FIRST; FIRST = each(first); H = collections.Counter()
    for k, (o, A, _) in FIRST.items(): PARTS[k] = o; H.update(bits(A).tolist())
    LISTS = pick(H)
def pick(H, n=128, more=2000):
    """axis lists for the axis sets H {bits: uses}: n lists with a one-byte index and then others with two, as long as they pay for themselves"""
    S = np.array([s for s in H if s]); W = np.array([H[int(s)] for s in S], float); cur = np.full(len(S), NAX + 1.); F = []
    def greedy(cand, index, end):
        nonlocal cur; gain = np.full(len(cand), 1e18)
        while len(F) < end:
            i = int(gain.argmax()); l = int(cand[i]); m = (S & ~l) == 0; v = (np.maximum(cur - POP[l] - index, 0) * W)[m].sum() - (index and 4 + POP[l]); gain[i] = v
            if v >= np.partition(gain, -2)[-2]:
                if v <= 0: break
                cur[m] = np.minimum(cur[m], POP[l] + index); gain[i] = -1; F.append(l)
    cur[:] = NAX; F.append(ALL - 1); greedy(S[np.argsort(-W * POP[S])][:6000], 0, n); greedy(S[np.argsort(-W * np.maximum(cur - POP[S] - 1, 0))][:5000], 1, n + more); return F
def final(k):
    o, A0, T0_ = FIRST[k]; K = len(o["P"]); A, T, L, B, _ = code(o, USES[k][1], width=3, lists=LISTS, other=1e6); L = L.astype(np.int64)
    for z in np.flatnonzero(B > 1e5):          # no code found within a list this time: take the first one, with the best list
        A[z], T[z] = A0[z], T0_[z]; u = int(bits(A[z:z + 1])[0]); size = lambda l: refbytes([A[z][j] if j < K else 0 for j in range(NAX) if l >> j & 1], T[z]); L[z] = min((l for l in LISTS[:128] if not u & ~l), key=size); B[z] = size(L[z])
    L[~A.any(1)] = 0; return k, A, T, L, B
if __name__ == "__main__":
    src, refit, dst = sys.argv[1:4]; T0 = time.time(); G = pickle.load(open(src, "rb"))["glyphs"]; R = pickle.load(open(refit, "rb")); PARTS = {k: rescale(o) for k, o in R["parts"].items()}; USES = R["uses"]; rest = shareall(R["loose"]); pairs()
    for r in range(int(os.environ.get("ROUNDS", 1))): chooselists(); PARTS.update((k, o) for k, (o,) in each(retrain, 1).items()); log("trained with the axis lists"); rest = shareall(rest)
    chooselists(); plan = collections.defaultdict(list); out = {}; total = n = 0
    def add(k, o, who, A, T, L):
        out[k] = tuple(o[x] for x in ("sigs", "c", "Dp", "Dn", "P"))
        for (g, js), a, t, l in zip(who, A.tolist(), T.tolist(), L.tolist()): plan[g].append((tuple(js), k, l, a, t))
    for k, (A, T, L, B) in each(final).items(): add(k, PARTS[k], USES[k][0], A, T, L); total += B.sum(); n += len(B)
    for k, (o, who, T) in R["fixed"].items(): add(k, o, who, np.zeros((len(who), 0), int), T, np.zeros(len(who), int)); total += sum(refbytes([], t) for t in T); n += len(who)
    for u in plan.values(): u.sort(key=lambda u: u[0])
    used = collections.Counter(u[2] for v in plan.values() for u in v if u[2]); log(f"{len(out)} parts, {n} references, {total:.0f} bytes, {total / n:.2f} each, {len(used)} axis lists"); pickle.dump(dict(parts=out, uses=dict(plan), lists=[l for l, _ in used.most_common()]), open(dst, "wb"), 4)
