"""Leave out what parts can do without; used by assign.py.

A direction of an axis is stored as two variation regions: what it does at every weight, and what bold adds.  Each takes about a byte for every number of
the part, and a renderer of CFF2 reads these numbers for every use.  A direction may keep both sides, do the same at all weights, change nothing at the lightest
weight, or go, if the part and its uses then take fewer bytes after training them again.  In CFF2 a coordinate also needs no deltas at all if its point
always moves like the one before it, so points that nearly do so are tied to each other.  A part names a list of regions there, which parts with the same
regions share (10 bytes and 2 per region, and nothing in a TTF), so all parts choose their steps together."""
import collections, numpy as np
from parts import *
NEAR = 6          # units: points that move more differently are not worth trying

def without(o, i, what):
    """the part without one side of direction i, or without the whole direction; the first half of the directions are the positive ones.
    Or with coordinate i of the light outline tied to coordinate `what`"""
    if not isinstance(what, str): g = o["tie"].copy(); g[g == g[i]] = g[what]; return whole(level(dict(o, tie=g)))
    K = len(o["P"]); z = "Dp" if i < K else "Dn"; D = o[z].copy(); d = D[i % K]; h = len(d) // 2
    if what == "gone": d[:] = 0
    elif what == "same": d[:] = np.tile(np.rint((d[:h] + d[h:]) / 2).astype(np.int64), 2)
    else: d[:h] = 0
    return dict(o, **{z: D})
def live(o):
    """the part without axes that do nothing"""
    j = np.flatnonzero(o["Dp"].any(1) | o["Dn"].any(1)); return dict(o, Dp=o["Dp"][j], Dn=o["Dn"][j], P=[o["P"][i] for i in j])
def regions(o): (a, b), (c, d) = sides(o["Dp"]), sides(o["Dn"]); return tuple((j, p, s) for j, p in enumerate(o["P"]) for s, x in enumerate((a[j], b[j], c[j], d[j])) if x)
def price(o, X, alt, lists): return np.minimum(code(o, X, lists=lists, other=1e6)[3] + slow(o), alt)
def total(o, X, alt, lists): return float(price(o, X, alt, lists).sum()) + partbytes(o)
def steps(o, X, alt, lists, cap=1200, probe=40, rounds=4):
    """leave out one thing after the other -> [(bytes of the part and all its uses, part)], with the part as it is at first.
    What an option costs is found by coding up to `probe` of the uses that it touches again"""
    out = [(total(o, X, alt, lists), o)]; f = 1.; every = X, alt; h = X.shape[1] // 2; before = np.arange(h) - 2; p = 0
    for s in o["sigs"]: w = sum(LEN[x] for x in s); before[2 * p:2 * p + 2] = (2 * (p + w) - 2 + np.arange(2)) if s[-1] == "c" else -1; p += w          # the coordinate that comes before each one in its contour
    o = dict(o, tie=np.arange(h))
    if len(X) > cap: i = np.random.default_rng(0).choice(len(X), cap, False); f = len(X) / cap; X, alt = X[i], alt[i]
    K = len(o["P"]); rng = np.random.default_rng(0); tune = lambda o: train(o, X, alt, rounds, n=cap, lists=lists, f=f); v, q = tune(o)
    while True:
        A, _, _, B, _ = code(q, X, lists=lists, other=1e6); B += slow(q); used = B < alt; opts = []; pb = partbytes(q); a, b = (np.concatenate(x) for x in zip(sides(q["Dp"]), sides(q["Dn"])))
        for i in np.flatnonzero(a | b).tolist():
            u = np.flatnonzero(used & ((A[:, i % K] > 0) if i < K else (A[:, i % K] < 0))); g = f
            if len(u) > probe: g = f * len(u) / probe; u = rng.choice(u, probe, False)
            for what in ("same", "bold", "gone") if a[i] and b[i] else ("gone",):
                p = without(q, i, what); less = slow(q) - slow(p); gain = pb - partbytes(p) + less * used.sum() * f
                if gain > 0: opts.append((gain - (price(p, X[u], alt[u], lists) + less - np.minimum(B[u], alt[u])).sum() * g if len(u) else gain, i, what))
        u = np.flatnonzero(used); g = f
        if len(u) > probe: g = f * len(u) / probe; u = rng.choice(u, probe, False)
        way = changes(q)[0].ravel()
        for i in np.flatnonzero((way <= NEAR) & (way > 0)).tolist():
            p = without(q, i, int(before[i])); less = slow(q) - slow(p); gain = pb - partbytes(p) + less * used.sum() * f
            if gain > 0 and len(u): opts.append((gain - (price(p, X[u], alt[u], lists) + less - np.minimum(B[u], alt[u])).sum() * g, -1 - i, int(before[i])))
        best = sorted({x[1]: x for x in sorted(opts)}.values(), reverse=True); good = [x for x in best if x[0] > 0]; tries = []; n = len(good)
        while n: tries.append(good[:n]); n //= 3
        for t in tries + [[x] for x in best[len(good):len(good) + 2] if x[0] > -.5 * h]:          # all good ones together, a third of them, ...; then two that almost pay
            p = q
            for _, i, what in t: p = without(p, i if i >= 0 else -1 - i, what)
            c = tune(p)
            if c[0] < v: v, q = c; out.append((total(q, *every, lists), q)); break
        else: break
    p = train(q, X, alt, 2 * rounds, n=cap, lists=lists, f=f)[1]; return out + [(total(p, *every, lists), p)]
def choose(S):
    """S: {key: steps}.  One step for each part, so that all parts, uses and lists of regions take the fewest bytes -> {key: part}"""
    S = {k: [(v, regions(q), q) for v, q in ((v, live(q)) for v, q in s)] for k, s in S.items()}; need = collections.defaultdict(dict); price = lambda r: 6 + len(r)
    for k, s in S.items():
        for v, r, _ in s: need[r][k] = min(v, need[r].get(k, 1e18))
    on = {s[0][1] for s in S.values()}; now = {k: min((v, r) for v, r, _ in s if r in on) for k, s in S.items()}; more = True
    while more:          # open the list that saves most, and close those that don't pay
        more = False; gain = {r: sum(max(0., now[k][0] - v) for k, v in u.items()) - price(r) for r, u in need.items() if r not in on}
        while gain:
            r = max(gain, key=gain.get)
            if gain[r] <= .5: break
            g = sum(max(0., now[k][0] - v) for k, v in need[r].items()) - price(r)          # the others have moved on since
            if g < gain[r] - .01: gain[r] = g; continue
            on.add(r); more = True; del gain[r]
            for k, v in need[r].items(): now[k] = min(now[k], (v, r))
        for r in sorted(on, key=lambda r: len(need[r])):
            u = [k for k in need[r] if now[k][1] == r]; other = {k: min(((v, q) for v, q, _ in S[k] if q in on and q != r), default=None) for k in u}
            if None in other.values() or sum(other[k][0] - now[k][0] for k in u) >= price(r): continue
            on.discard(r); now.update(other); more = more or bool(u)
    return {k: min(((v, q) for v, r, q in s if r == now[k][1]), key=lambda x: x[0])[1] for k, s in S.items()}, sum(v for v, _ in now.values()), sum(map(price, {r for _, r in now.values()}))
