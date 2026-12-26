"""Fit every part, then pick the cheapest description of every glyph.
While fitting, simple estimates stand for the bytes of a reference.  The choice between a part, the smaller parts within it and single strokes uses the
real prices of parts.py, with the time to draw.
usage: choose.py GLYPHS.pkl NODES.pkl OUT.pkl [tol] [kmax]"""
import sys, os, pickle, time, collections, itertools, numpy as np
from multiprocessing import get_context
from fit import *
import build, parts
Pool = get_context("fork").Pool
src, nod, dst = sys.argv[1:4]; TOL = float(sys.argv[4]) if len(sys.argv) > 4 else 2.; KMAX = int(sys.argv[5]) if len(sys.argv) > 5 else 16
T0 = time.time(); D = pickle.load(open(src, "rb")); G = D["glyphs"]; ORIG = D["bytes"]; N = pickle.load(open(nod, "rb"))
def log(*a): print("[%4.0fs]" % (time.time() - T0), *a, flush=True)
SIGC = {}
def sg(s):
    if s not in SIGC: SIGC[s] = rot(s)[0]
    return SIGC[s]
CH = 8000
def litjob(r): return [[build.weight([c]) for c in G[g]] for g in r]          # the bytes of every contour alone
def strokejob(a):
    """single contours with the same signature, over the whole font"""
    s, items = a; tr = items if len(items) <= 6000 else [items[i] for i in np.random.default_rng(0).choice(len(items), 6000, False)]
    al = np.array([LIT[g][j] for g, j in tr]); sigs, X, _ = align([[G[g][j]] for g, j in tr]); M = fitall(sigs, X, al * 1., TOL, KMAX, 8); Xa = X[:4000]
    finish(Xa, al[:4000] * 1., [m for m in M if (setattr(m, "members", m.members[m.members < 4000]) or True)], TOL)   # reshapes the models
    for m in M: m.members = m.err = m.A = m.t = m.k = None
    return s, M
def alignone(s, items):
    """align contours to one signature: rotations are resolved against each model later, here by corner position"""
    out = []
    for g, j in items:
        P = prep(G[g][j])[1]; n = P.shape[1] // 2; b = P[:, 0] - P[0].min(0); out.append(P[np.argmin(b[:, 0] - b[:, 1])])
    return np.rint(np.array(out)).astype(np.int32).reshape(len(items), -1)
def strokeapply(a):
    s, items = a; al = np.array([LIT[g][j] for g, j in items]) * 1.; X = alignone(s, items); C, I, K, A, T = finish(X, al, SM[s], TOL)
    return [(g, j, float(C[i]), (s, int(I[i])), int(K[i]), list(A[i]), T[i].tolist()) for i, (g, j) in enumerate(items) if I[i] >= 0]

def model(m): return parts.rescale(dict(sigs=list(m.sigs), c=m.c, Dp=np.asarray(m.Dp).reshape(-1, len(m.c)), Dn=np.asarray(m.Dn).reshape(-1, len(m.c)), P=[int(p) for p in m.P]))
def partjob(a):
    key, nodes = a; t0 = time.process_time(); insts = [[G[N[i][0]][j] for j in N[i][3]] for i in nodes]
    sigs, X, info = align(insts); nc = len(sigs); ln = [sum(1 if x == "l" else 3 for x in s) for s in sigs]; o = np.cumsum([0] + ln); T = o[-1]; m = len(nodes)
    alt = np.array([[BASE[N[i][0]][N[i][3][q]] for q in inf] for i, inf in zip(nodes, info)])
    def cols(ch):
        c = np.concatenate([np.arange(o[x], o[x + 1]) for x in ch]); c = np.concatenate([c, c + T]); return np.stack([2 * c, 2 * c + 1], 1).ravel()
    sub = np.arange(m) if m <= 300 else np.random.default_rng(0).choice(m, 300, False); k = m / len(sub); memo = {}
    def cost(ch):
        if ch not in memo:
            al = alt[sub][:, list(ch)].sum(1); q = best1(X[sub][:, cols(ch)], al, Coster([sigs[c] for c in ch]), TOL, KMAX) if len(ch) > 1 else None
            memo[ch] = al.sum() * k - (max(0, (q.save + q.fixed) * k - q.fixed) if q else 0)
        return memo[ch]
    P = [(c,) for c in range(nc)]; lim = 6 + min(60, m / 15)
    while len(P) > 1 and time.process_time() - t0 < lim:
        pr = list(itertools.combinations(P, 2)); 
        if len(pr) > 45:   # many contours: only try neighbours in canonical position
            ctr = {p: X[:, cols(p)].reshape(m, -1, 2).mean((0, 1)) for p in P}; pr = sorted(pr, key=lambda q: np.abs(ctr[q[0]] - ctr[q[1]]).sum())[:45]
        b = min(((cost(tuple(sorted(x + y))) - cost(x) - cost(y), x, y) for x, y in pr), key=lambda q: q[0])
        if b[0] >= 0: break
        P = [p for p in P if p not in b[1:]] + [tuple(sorted(b[1] + b[2]))]
    models = []; use = [[] for _ in nodes]
    for ch in P:
        if len(ch) < 2: continue
        Xc = X[:, cols(ch)]; al = alt[:, list(ch)].sum(1)
        M = fitall([sigs[c] for c in ch], Xc, al, TOL, KMAX); b0 = len(models)
        if not M: continue
        C, I, Ks, As, Ts = finish(Xc, al, M, TOL); O = [model(q) for q in M]; models += [(q.sigs, q.c, q.Dp, q.Dn, q.P, parts.partbytes(e)) for q, e in zip(M, O)]
        for q, e in enumerate(O): z = np.flatnonzero(I == q); B = parts.cost(e, Xc[z])[2] if len(e["P"]) and len(z) else C[z]; C[z] = np.where(B < 1e5, B, C[z]) + parts.slow(e)
        for i in np.flatnonzero(I >= 0): use[i].append((tuple(N[nodes[i]][3][info[i][c]] for c in ch), b0 + int(I[i]), int(Ks[i]), list(As[i]), Ts[i].tolist(), float(C[i])))
    return key, nodes, models, use

if __name__ == "__main__":
    nw = int(os.environ.get("JOBS", 22)); ng = len(G)
    with Pool(nw) as p: r = p.map(litjob, [range(i, min(i + 500, ng)) for i in range(0, ng, 500)])
    LIT = [x for y in r for x in y]; log("contours as own outlines", round(sum(map(sum, LIT))), "original", sum(ORIG))
    inpart = {n[0] for n in N}; by = collections.defaultdict(list)
    for g in sorted(inpart):
        for j, c in enumerate(G[g]): by[sg(c[0])].append((g, j))
    by = {s: v for s, v in by.items() if len(v) >= 30}
    with Pool(nw) as p: SM = {s: m for s, m in p.imap(strokejob, sorted(by.items(), key=lambda x: -len(x[1])), 1) if m}
    BASE = [list(x) for x in LIT]; STROKE = {}
    jobs = [(s, by[s][i:i + CH]) for s in SM for i in range(0, len(by[s]), CH)]
    with Pool(nw) as p:
        for r in p.imap(strokeapply, jobs, 1):
            for g, j, c, m, k, A, t in r: BASE[g][j] = c; STROKE[g, j] = (m, k, A, t)
    log("strokes: signatures", len(SM), "models", sum(map(len, SM.values())), "contours", sum(map(len, by.values())), "as components", len(STROKE), "base cost", round(sum(map(sum, BASE))))
    parts.ALONE.update(((g, j), b + 8.) for g in inpart for j, b in enumerate(LIT[g])); W = parts.worth(G, [(g, j) for g in sorted(inpart) for j in range(len(G[g]))], [model(m) for v in SM.values() for m in v if len(m.P)], None, nw); REAL = {g: [min(W[g, j][:2]) for j in range(len(G[g]))] for g in inpart}; log("real price of all contours as strokes", round(sum(map(sum, REAL.values()))))
    grp = collections.defaultdict(list)
    for i, n in enumerate(N):
        if 2 <= len(n[3]) <= 16: grp[(n[1], n[2], tuple(sorted(sg(G[n[0]][j][0]) for j in n[3])))].append(i)
    pool = collections.defaultdict(list); jobs = []
    for (c, s, k), v in grp.items():
        if len(v) >= 60: jobs.append(((c, s, k), v))
        else: pool[c, k] += v
    jobs += [((c, "", k), v) for (c, k), v in pool.items() if len(v) >= 3]; jobs.sort(key=lambda x: -len(x[1]) * len(x[0][2]))
    log("part groups", len(jobs), "nodes", sum(len(v) for _, v in jobs)); MODELS = []; own = {}
    with Pool(nw) as p:
        for q, (key, nodes, models, use) in enumerate(p.imap(partjob, jobs, 1)):
            b = len(MODELS); MODELS += [(key,) + m for m in models]
            for i, u in zip(nodes, use):
                if u: own[i] = [(c, b + m, k, A, t, rc) for c, m, k, A, t, rc in u]
            if q % 1000 == 0: log("  fitted groups", q, "models", len(MODELS))
    log("models", len(MODELS), "nodes with a part model", len(own))
    alive = np.ones(len(MODELS), bool); fixed = np.array([m[-1] for m in MODELS]); roots = [i for i, n in enumerate(N) if n[4] < 0]
    for it in range(12):
        users = np.zeros(len(MODELS), int); sav = np.zeros(len(MODELS)); total = 0.; plan = {}
        best = [None] * len(N)
        for i in range(len(N) - 1, -1, -1):       # children come after parents
            n = N[i]; b = REAL[n[0]]; base = sum(b[j] for j in n[3]); o = [u for u in own.get(i, ()) if alive[u[1]]]
            cov = set().union(*[u[0] for u in o]) if o else (); co = sum(u[5] for u in o) + sum(b[j] for j in n[3] if j not in cov) if o else 1e18
            ch = best[n[5][0]][0] + best[n[5][1]][0] if n[5] else base; alt = min(ch, base)
            best[i] = (co, "own", o, alt) if co < alt else (ch, "kids", None, None) if n[5] and ch <= base else (base, "base", None, None)
        for i in roots:
            total += best[i][0]; st = [i]; pl = []
            while st:
                x = st.pop(); b = best[x]
                if b[1] == "kids": st += N[x][5]
                elif b[1] == "own":
                    r = REAL[N[x][0]]; tot = sum(r[j] for u in b[2] for j in u[0]) - sum(u[5] for u in b[2]); gain = b[3] - b[0]
                    for u in b[2]: users[u[1]] += 1; sav[u[1]] += gain * (sum(r[j] for j in u[0]) - u[5]) / max(tot, 1e-9)
                    pl += b[2]
            plan[N[i][0]] = pl
        used = users > 0; fx = fixed[used].sum(); log("round", it, "models used", used.sum(), "fixed", round(fx), "refs", round(total), "total", round(total + fx))
        thr = [.4, .6, .8, 1, 1, 1, 1, 1, 1, 1, 1, 1][it]; bad = alive & (sav < fixed * thr); 
        if thr == 1 and not (bad & used).any(): break
        alive &= ~bad
    pickle.dump(dict(plan=plan, models={int(i): MODELS[i] for i in np.flatnonzero(used)}, strokes=STROKE, smodels={s: [(m.sigs, m.c, m.Dp, m.Dn, m.P, m.fixed) for m in v] for s, v in SM.items()}, tol=TOL), open(dst, "wb"), 4)
    log("components per glyph %.2f" % np.mean([len(v) for v in plan.values()]), "written", dst)
