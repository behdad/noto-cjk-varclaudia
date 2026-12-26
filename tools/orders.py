"""Find the different contour orders each part is drawn in.
usage: orders.py FAMILY WORKDIR DATADIR   ->  DATADIR/contour-orders-FAMILY.tsv and WORKDIR/orders.FAMILY.*.png"""
import sys, pickle, collections, numpy as np
from multiprocessing import get_context
from fit import *
from sheet import sheet
F, W, DD = sys.argv[1:4]; D = pickle.load(open(f"{W}/{F}.pkl", "rb")); G = D["glyphs"]; N = pickle.load(open(f"{W}/{F}.nodes.pkl", "rb")); lab = pickle.load(open(f"{W}/{F}.lab.pkl", "rb"))
grp = collections.defaultdict(list)
for i, n in enumerate(N):
    if n[4] >= 0 and 2 <= len(n[3]) <= 16: grp[n[1], n[2], tuple(sorted(rot(G[n[0]][j][0])[0] for j in n[3]))].append(i)
ks = sorted((k for k, v in grp.items() if len(v) >= 40), key=lambda k: -len(grp[k])); rows = []; cells = []; LABELS = []; o_ = lambda x: ' '.join(map(str, x))
NOTES = {}
try:
    for l in open(f"{DD}/contour-order-notes.tsv", encoding="utf-8"):
        a = l.rstrip("\n").split("\t")
        if len(a) >= 6 and a[0] == F: NOTES[a[1], a[2], int(a[3]), a[4]] = a[5]
except FileNotFoundError: pass
def variants(k):
    v = grp[k]; full = len(v); v = v if full <= 400 else [v[i] for i in np.random.default_rng(0).choice(full, 400, False)]
    sigs, X, info = align([[G[N[i][0]][j] for j in N[i][3]] for i in v]); C = collections.defaultdict(list)
    for i, inf in zip(v, info): C[tuple(np.argsort(np.argsort([N[i][3][q] for q in inf])).tolist())].append(i)
    return k, full, len(v), len(sigs), dict(C)
with get_context("fork").Pool(6) as pool: RES = pool.map(variants, ks, 4)
RANK = collections.Counter()
for k, full, nsam, nsig, C in RES:
    RANK[k[:2]] += 1
    top = max(C, key=lambda p: len(C[p])); inv = np.argsort(top)          # number the contours by the commonest order
    var = []
    for p, m in sorted(C.items(), key=lambda x: -len(x[1])):
        order = [int(np.flatnonzero(inv == c)[0]) for c in np.argsort(p)]; pl = collections.Counter()
        for i in m:
            t = N[i][3]; n = len(G[N[i][0]]); s = sorted(t); pl["split" if s[-1] - s[0] + 1 != len(s) else "first" if s[0] == 0 else "last" if s[-1] == n - 1 else "middle"] += 1
        var.append((order, m, pl))
    for q, (order, m, pl) in enumerate(var):
        if len(m) < max(3, .01 * nsam) and q: continue
        o = " ".join(map(str, order)); ex = "".join(dict.fromkeys(chr(lab[N[i][0]]) for i in m[::max(1, len(m) // 8)])); note = NOTES.get((k[0], k[1], RANK[k[:2]], o))
        rows.append((k[0], k[1], nsig, full, nsam, q + 1, o, len(m), " ".join("%s:%d" % x for x in pl.most_common()), ex[:10], "eyeballed" if note else "auto", note or ""))
        if len(cells) < 240 and q < 5 and (len(var) > 1):
            i = m[len(m) // 2]; g = N[i][0]; LABELS.append((k[0], k[1], o_(order), chr(lab[N[m[len(m) // 2]][0]]))); cells.append(("%s%s v%d %d%% [%s]" % (k[0], k[1], q + 1, 100 * len(m) / nsam, o), G[g], [N[i][3].index(j) if j in N[i][3] else None for j in range(len(G[g]))]))
with open(f"{DD}/contour-orders-{F}.tsv", "w", encoding="utf-8") as f:
    print("# contours are numbered by the part's commonest order; 'order' lists them as drawn. Counts are over 'sampled' uses.", file=f)
    print("part", "slot", "contours", "uses", "sampled", "variant", "order", "count", "placement", "examples", "status", "note", sep="\t", file=f)
    for r in rows: print(*r, sep="\t", file=f)
for p in range(0, len(cells), 48): sheet(cells[p:p + 48], f"{W}/orders.{F}.{p // 48}.png", 8, 190, 1, True)
nv = collections.Counter(); 
for r in rows: nv[r[0], r[1], r[2], r[3]] += 1
print(F, "parts", len(nv), "with one order", sum(x == 1 for x in nv.values()), "with several", sum(x > 1 for x in nv.values()), "rows", len(rows), "sheet cells", len(cells))
open(f"{W}/cells.%s.tsv" % F, "w").write("".join("\t".join((str(i),) + l) + "\n" for i, l in enumerate(LABELS)))
