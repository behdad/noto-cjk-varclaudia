"""Decide which part draws what, and code every reference.

Every glyph takes the cheapest parts for the nodes of its decomposition tree.  Any node may take any part of the same structure, and any contour that is
left any part for its kind of contour; parts that don't pay for themselves go.  Strokes are joined two by two where that saves bytes (pairs.py).  Once the axis
lists are chosen, the parts are trained again with the true price of each reference, and the uses are given out again.  At last, the parts leave out what
they can do without (thin.py).
usage: assign.py GLYPHS.pkl NODES.pkl REFIT.pkl PLAN.pkl     JOBS: number of processes"""
import os, pickle, sys, time, collections, functools, numpy as np
import build, thin
from fit import refbytes, rot
from parts import *
from pairs import contour, pairs
from multiprocessing import get_context
NAX = build.NAX; ALL = 1 << NAX; POP = np.array([bin(i).count("1") for i in range(ALL)], np.int64);
LISTS = None          # the axis lists, once they are chosen
ORDER = True
JOBS = int(os.environ.get("JOBS", 22))
def pool(): return get_context("fork").Pool(JOBS)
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
    s, M, X, alt, own = a; C = prices(M, X, 1 if len(M) == 1 else 5 if len(M[0]["sigs"]) == 1 else 6, own, LISTS) + np.array([slow(o) for o in M], np.float32); pb = np.array([partbytes(o) for o in M], float); on = keep(C, alt, pb); I = np.full(len(X), -1); m = np.arange(len(X))
    if on: b = C[:, on].argmin(1); I = np.where(C[m, np.array(on)[b]] < alt, np.array(on)[b], -1)
    return on, I, np.where(own >= 0, C[m, own], alt).clip(max=1e3).sum() + pb.sum(), np.where(I >= 0, C[m, I], alt).sum() + pb[on].sum()
def trees(path, fixed):
    """{glyph: contours of the nodes of its tree}, for all glyphs with parts, but without the contours of fixed uses"""
    have = {g for w, _, _ in USES.values() for g, _ in w}; taken = {(g, j) for _, w, _ in fixed.values() for g, js in w for j in js}; out = collections.defaultdict(set)
    [out[g].add(tuple(sorted(js))) for g, _, _, js, *_ in pickle.load(open(path, "rb")) if g in have and 1 < len(js) <= 16 and not any((g, j) in taken for j in js)]; return {g: sorted(v) for g, v in out.items()}
def nodes(a):
    """nodes of the decomposition trees with the structure of a part -> {structure: ([(glyph, contours)], outlines)}"""
    out = collections.defaultdict(lambda: ([], []))
    for g, sets in a:
        C = {j: contour(G[g][j]) for j in {j for js in sets for j in js}}
        for js in sets: js = sorted(js, key=lambda j: (*C[j][:2], j)); w, X = out[tuple(C[j][0] for j in js)]; w.append((g, tuple(js))); X.append(np.concatenate([C[j][2] for j in js], 1).ravel())
    return {s: (w, np.array(X, np.int32)) for s, (w, X) in out.items() if s in STRUCT}
def priced(a): at, M, X, own = a; return at, prices(M, X, 1 if len(M) == 1 else 6, own, LISTS) + np.array([slow(o) for o in M], np.float32)
def covers(a):
    """glyphs: [(price of each contour as a stroke, [(contours as bits, price, index)])] -> index of each part that the cheapest cover of a glyph takes, and what its contours cost without it"""
    out = []
    for one, sets in a:
        by = collections.defaultdict(list); [by[j].append(c) for c in sets for j in range(c[0].bit_length()) if c[0] >> j & 1]
        @functools.lru_cache(None)
        def go(m, but=-1):
            if not m: return 0., ()
            i = (m & -m).bit_length() - 1; v, u = go(m & m - 1); best = v + one[i], u
            for c, x, q in by[i]:
                if not c & ~m and q != but:
                    v, u = go(m & ~c)
                    if v + x < best[0]: best = v + x, u + (q,)
            return best
        full = 0; at = {q: c for c, _, q in sets}
        for c in at.values(): full |= c
        out += [(q, go(at[q], q)[0]) for q in go(full)[1]]
    return out
def cover(loose):
    """parts of several contours: every glyph takes the cheapest parts for the nodes of its tree, and parts that don't pay for themselves go.  loose: contours without a part -> the same, afterwards"""
    global STRUCT; by = collections.defaultdict(list); J = {}; free = set(loose)
    for k, o in PARTS.items():
        if len(o["sigs"]) > 1: by[tuple(sorted(o["sigs"]))].append(k)
    for s, ks in by.items():
        M = []; who = []; X = []; own = []
        for q, k in enumerate(ks): o = PARTS[k]; cs, p = standard(o); w, x, _ = USES[k]; M.append(dict(o, sigs=[o["sigs"][i] for i in cs], c=o["c"][p], Dp=o["Dp"][:, p], Dn=o["Dn"][:, p])); X.append(x[:, p]); own += [q] * len(w); who += [(g, tuple(js[i] for i in cs)) for g, js in w]
        J[s] = ks, M, who, X, own
    STRUCT = set(J); seen = {(g, frozenset(js)) for _, _, who, _, _ in J.values() for g, js in who}; T = [(g, [js for js in v if (g, frozenset(js)) not in seen]) for g, v in TREES.items()]; now = {(g, j) for g, js in seen for j in js}
    with pool() as p:
        # in a fixed order: it decides between equally cheap parts, and every build has to give the same fonts
        for r in p.imap(nodes, [T[i:i + 300] for i in range(0, len(T), 300)]):
            for s, (w, x) in r.items(): J[s][2].extend(w); J[s][3].append(x); J[s][4].extend([-1] * len(w))
    J = {s: (ks, M, who, np.concatenate(X), np.array(own)) for s, (ks, M, who, X, own) in J.items()}; n = {s: len(j[2]) for s, j in J.items()}; C = {s: np.empty((n[s], len(j[1])), np.float32) for s, j in J.items()}
    with pool() as p:
        for (s, i), c in p.imap_unordered(priced, sorted((((s, i), M, X[i:i + 3000], own[i:i + 3000]) for s, (_, M, _, X, own) in J.items() for i in range(0, len(X), 3000)), key=lambda j: -len(j[1]) * len(j[2]))): C[s][i:i + len(c)] = c
    W = worth(G, dict.fromkeys((g, j) for _, _, who, _, _ in J.values() for g, js in who for j in js) | dict.fromkeys(loose) | dict.fromkeys((g, js[0]) for k, o in PARTS.items() if len(o["sigs"]) == 1 for g, js in USES[k][0]), [o for o in PARTS.values() if len(o["sigs"]) == 1], LISTS, JOBS); one = {x: min(v[:2]) for x, v in W.items()}
    pb = {s: np.array([partbytes(o) for o in j[1]], float) for s, j in J.items()}; on = {s: list(range(len(j[0]))) for s, j in J.items()}; at = [(g, sum(1 << j for j in js), s, i) for s, j in J.items() for i, (g, js) in enumerate(j[2])]; r = 0
    while True:
        P = {s: C[s][:, on[s]].min(1) if on[s] else np.full(n[s], 1e6) for s in J}; B = collections.defaultdict(list)
        for q, (g, m, s, i) in enumerate(at):
            if P[s][i] < 1e5: B[g].append((m, float(P[s][i]), q))
        L = [([one.get((g, j), 0.) for j in range(len(G[g]))], v) for g, v in B.items()]; use = {s: ([], []) for s in J}
        with pool() as p:
            for u in p.imap(covers, [L[i:i + 200] for i in range(0, len(L), 200)]):
                for q, v in u: s = at[q][2]; use[s][0].append(at[q][3]); use[s][1].append(v)
        U = {s: (np.array(i, int), np.array(v, np.float32)) for s, (i, v) in use.items()}; new = {s: [on[s][q] for q in keep(C[s][i][:, on[s]], v, pb[s][on[s]])] if on[s] else [] for s, (i, v) in U.items()}; r += 1; same = new == on; old, on = on, new
        log(f"covers, round {r}: {sum(map(len, old.values()))} parts for {sum(len(i) for i, _ in U.values())} uses save {sum(float((v - C[s][i][:, old[s]].min(1)).sum() - pb[s][old[s]].sum()) for s, (i, v) in U.items() if len(i)):.0f} bytes")
        if same: break
    done = set()
    for s, (ks, M, who, X, _) in J.items():
        i, v = U[s]; b = np.array(on[s])[C[s][i][:, on[s]].argmin(1)] if len(i) else i
        for k in ks: del PARTS[k], USES[k]
        for q in on[s]:
            z = np.flatnonzero(b == q)
            if len(z): PARTS[ks[q]] = M[q]; USES[ks[q]] = [who[a] for a in i[z]], X[i[z]], v[z]; done.update((who[a][0], j) for a in i[z] for j in who[a][1])
    for k in [k for k, o in PARTS.items() if len(o["sigs"]) == 1]:          # contours that a part of several draws now
        i = [z for z, (g, js) in enumerate(USES[k][0]) if (g, js[0]) not in done]
        if len(i) < len(USES[k][0]): w, X, v = USES[k]; USES[k] = [w[z] for z in i], X[i], v[i]
    return list((now | free) - done), W
def shareall(loose):
    """loose: contours without a part -> those that stay without"""
    loose, W = cover(loose); by = collections.defaultdict(list); free = collections.defaultdict(list); jobs = []; who = {}; a = b = n = 0; left = []
    for k, o in PARTS.items():
        if len(o["sigs"]) == 1: by[o["sigs"][0]].append(k)
    for g, j in loose: free[rot(G[g][j][0])[0]].append((g, j))
    for s, ks in by.items():          # parts of one contour, by its kind
        f = free.pop(s, []); who[s] = [w for k in ks for w in USES[k][0]] + [(g, (j,)) for g, j in f]; X = np.concatenate([USES[k][1] for k in ks] + ([single(G, f)] if f else []))
        jobs.append((s, [PARTS[k] for k in ks], X, np.array([W[g, js[0]][0] for g, js in who[s]], np.float32), np.array([q for q, k in enumerate(ks) for _ in USES[k][0]] + [-1] * len(f))))
    jobs.sort(key=lambda j: -len(j[2]))
    with pool() as p:
        for (s, M, X, alt, _), (on, I, x, y) in zip(jobs, p.imap(shared, jobs, 1)):
            a += x; b += y; n += len(on); ks = by[s]; left += [(who[s][i][0], who[s][i][1][0]) for i in np.flatnonzero(I < 0)]
            for k in ks: del PARTS[k], USES[k]
            for q in on: i = np.flatnonzero(I == q); PARTS[ks[q]] = M[q]; USES[ks[q]] = [who[s][z] for z in i], X[i], alt[i]
    left += [w for f in free.values() for w in f]; log(f"parts for strokes: {sum(map(len, by.values()))} -> {n}, {a:.0f} -> {b:.0f} bytes, {len(left)} contours left"); return left

# Axis lists and final codes.
def bits(A): return ((A != 0) << np.arange(A.shape[1])).sum(1)
def first(k):
    """the shortest codes when any axis list is free, and (if ORDER) the axes in a common order: those with two-byte values first, then by use"""
    o = PARTS[k]; X = USES[k][1]; A, T, _, B, _ = code(o, X, other=0); z = np.flatnonzero(B > 1e5)
    if len(z) and LISTS: A[z], T[z], B[z] = cost(o, X[z], 1, LISTS)          # as when it was given out
    assert (B < 1e5).all(), k; p = np.lexsort((-(A != 0).sum(0), -((np.abs(A) > 127).sum(0) > .15 * len(A)).astype(int))) if ORDER else np.arange(len(o["P"])); o = dict(o, Dp=o["Dp"][p], Dn=o["Dn"][p], P=[o["P"][i] for i in p]); return k, o, A[:, p], T
def retrain(k): o = PARTS[k]; _, X, alt = USES[k]; return k, train(o, X, alt, 12, n=1000, lists=LISTS)[1]
def thinner(k): o = PARTS[k]; _, X, alt = USES[k]; return k, thin.steps(o, X, alt, LISTS)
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
    src, nodes_, refit, dst = sys.argv[1:5]; T0 = time.time(); G = pickle.load(open(src, "rb"))["glyphs"]; R = pickle.load(open(refit, "rb")); PARTS = {k: rescale(o) for k, o in R["parts"].items()}; USES = R["uses"]; TREES = trees(nodes_, R["fixed"]); rest = shareall(R["loose"]); rest += pairs(G, PARTS, USES, LISTS, JOBS, log)
    for r in range(int(os.environ.get("ROUNDS", 1))): chooselists(); PARTS.update((k, o) for k, (o,) in each(retrain, 1).items()); log("trained with the axis lists"); rest = shareall(rest)
    chooselists(); steps = {k: s for k, (s,) in each(thinner, 1).items()}; P, v, w = thin.choose(steps); log(f"left out what parts can do without: {sum(s[0][0] for s in steps.values()):.0f} -> {v:.0f} bytes, lists of regions {w}"); PARTS.update(P); rest = shareall(rest); ORDER = False
    chooselists(); plan = collections.defaultdict(list); out = {}; total = n = 0
    def add(k, o, who, A, T, L):
        out[k] = tuple(o[x] for x in ("sigs", "c", "Dp", "Dn", "P"))
        for (g, js), a, t, l in zip(who, A.tolist(), T.tolist(), L.tolist()): plan[g].append((tuple(js), k, l, a, t))
    for k, (A, T, L, B) in each(final).items(): add(k, PARTS[k], USES[k][0], A, T, L); total += B.sum(); n += len(B)
    for k, (o, who, T) in R["fixed"].items(): add(k, o, who, np.zeros((len(who), 0), int), T, np.zeros(len(who), int)); total += sum(refbytes([], t) for t in T); n += len(who)
    for g, v in plan.items(): v.sort(key=lambda u: u[0]); js = [j for u in v for j in u[0]]; assert len(js) == len(set(js)), g          # no contour is drawn twice
    used = collections.Counter(u[2] for v in plan.values() for u in v if u[2]); log(f"{len(out)} parts, {n} references, {total:.0f} bytes, {total / n:.2f} each, {len(used)} axis lists"); pickle.dump(dict(parts=out, uses=dict(plan), lists=[l for l, _ in used.most_common()]), open(dst, "wb"), 4)
