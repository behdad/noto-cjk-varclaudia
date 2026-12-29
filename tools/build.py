"""Write the VARC font, with CFF2 outlines if OUT ends in .otf, or cubic GLYF outlines if it ends in .ttf.
usage: build.py ORIGINAL.otf GLYPHS.pkl PLAN.pkl OUT MAP [speed] [iup] [cubic] [nest=NEST.pkl]
MAP receives the new glyph ID of every original glyph, as native uint32s, for the checkers.
speed: compile with fontTools' OPTIMIZE_FONT_SPEED, which writes one run of axis values per component.
iup: leave out GVAR deltas that follow from their neighbours: 1-2% smaller, but 31-54% slower to draw.
cubic: use no quadratic curves in GLYF.
nest: move the groups of references that nest.py found into hidden composites.

What is left of a composite outside the parts becomes a hidden glyph, too, equal ones once, or stays in the glyph itself
where nest.py asks for that.  layout.py finds the glyph order, in which CharStrings, LOCA and GVAR end before most
composites, and rebuilds GSUB and GPOS for it."""
import sys, os, pickle, time, copy, collections, numpy as np
from multiprocessing import get_context
from fontTools.ttLib import TTFont, newTable, OPTIMIZE_FONT_SPEED
from fontTools.ttLib.tables import otTables as ot, _f_v_a_r
from fontTools.misc.psCharStrings import T2CharString
from fontTools.cffLib import FontDict, PrivateDict
from fit import rot, refbytes
import charstring, glyf, layout, quad
T0 = time.time()
def log(*a): print("[%4.0fs]" % (time.time() - T0), *a, flush=True)
NAX = 16; AXES = ["wght"] + ["C%03d" % i for i in range(NAX)]; F = ot.VarComponentFlags
READ = .001          # bytes: what the time counts for that a renderer needs to read one number of CFF2; see parts.py

class Regions:
    """CFF2 variation regions over (wght, C000...); each component lists only the ones it uses"""
    def __init__(self): self.r = {(): 0}; self.reg = [("w",)]; self.idx = {("w",): 0}; self.data = {(0,): 0}
    def region(self, k): return self.idx.setdefault(k, len(self.idx))
    def vs(self, l): return self.data.setdefault(tuple(l), len(self.data))
    def tents(self):
        """axis -> (start, peak, end) for each region"""
        out = []
        for k in self.idx:
            t = {"wght": (0, 1, 1)} if "w" in k else {}
            if len(k) >= 3: p = k[1] / 16384; t[AXES[1 + k[0]]] = (0, p, p) if k[2] > 0 else (-p, -p, 0)
            out.append(t)
        return out
    def fit(self, comps, uses):
        """Make one list of two where that saves bytes: their parts then store zeros for each other's regions, and a renderer reads these for every use.
        Go on until the variation store fits in 65,535 bytes.  It may be larger, but some programs don't expect that.  -> comps with the new lists"""
        L = list(self.data); n = len(L); S = np.zeros((n, len(self.idx))); w = np.zeros(n); count = np.zeros(n, int); to = np.arange(n); live = np.ones(n, bool); room = 65535 - 12 - 6 * (1 + NAX) * len(self.idx)
        for i, l in enumerate(L): S[i, list(l)] = 1
        for (_, M, v), u in ((c, u) for c, u in zip(comps, uses) if type(c) is tuple): w[v] += np.diff(M[1:], axis=1, prepend=0).any(0).sum() * (1 + READ * u); count[v] += 1
        def cost(i):
            """what it costs to make one of list i and each other one, for each byte that it saves"""
            both = S @ S[i]; k = S.sum(1); c = (w[i] * (k - both) + w * (k[i] - both)) / (10 + 2 * both); c[~live] = c[[0, i]] = 1e9; return c          # list 0 is for outlines without axes
        C = np.array([cost(i) for i in range(n)]); C[0] = 1e9
        while C.min() < 1 or 10 * live.sum() + 2 * S.sum() > room:
            i, j = divmod(int(C.argmin()), n); assert C[i, j] < 1e9; to[to == j] = i; S[i] = np.maximum(S[i], S[j]); w[i] += w[j]; count[i] += count[j]; S[j] = 0; live[j] = False; C[j] = C[:, j] = 1e9; C[i] = C[:, i] = cost(i)
        old = n, 10 * n + 2 * sum(map(len, L)); new = {i: tuple(np.flatnonzero(S[i]).tolist()) for i in sorted(np.flatnonzero(live).tolist(), key=lambda i: (i > 0, -count[i]))}; self.data = {l: i for i, l in enumerate(new.values())}; out = []
        for c in comps:
            if type(c) is tuple: sigs, M, v = c; l = new[to[v]]; X = np.zeros((1 + len(l), *M.shape[1:]), M.dtype); X[0] = M[0]; X[[1 + l.index(r) for r in L[v]]] = M[1:]; c = sigs, X, self.data[l]
            out.append(c)
        log("lists of regions", *old, "->", len(new), 10 * len(new) + 2 * sum(map(len, new.values())), "bytes"); return out
    def extend(self, store):
        axes = 1 + NAX
        def reg(t):
            r = ot.VarRegion(); r.VarRegionAxis = []
            for a in AXES: x = ot.VarRegionAxis(); x.StartCoord, x.PeakCoord, x.EndCoord = t.get(a, (0, 0, 0)); r.VarRegionAxis.append(x)
            return r
        store.VarRegionList.Region = [reg(t) for t in self.tents()]; store.VarRegionList.RegionAxisCount = axes; store.VarRegionList.RegionCount = len(self.idx)
        store.VarData = []
        for l in self.data:
            v = ot.VarData(); v.ItemCount = 0; v.NumShorts = 0; v.VarRegionIndex = list(l); v.VarRegionCount = len(l); v.Item = []; store.VarData.append(v)
        store.VarDataCount = len(store.VarData)

def component(m, RG):
    """signatures, rows and region ids of a part; see charstring.py"""
    sigs, c, Dp, Dn, P = m[:5]; n = len(c) // 4; sp = lambda v: (v[:2 * n].reshape(n, 2), v[2 * n:].reshape(n, 2)); L, H = sp(np.asarray(c, int)); rows = [L, H - L]; ids = [RG.region(("w",))]
    for j, p in enumerate(P):
        for D, s in ((Dp[j], 1), (Dn[j], -1)):
            l, h = sp(np.asarray(D, int))
            if l.any(): rows.append(l); ids.append(RG.region((j, p, s)))
            if (h - l).any(): rows.append(h - l); ids.append(RG.region((j, p, s, "w")))
    o = np.argsort(ids); return sigs, np.array([rows[0]] + [rows[1 + i] for i in o]), sorted(ids)

def literal(cs):
    """the same for contours of the original"""
    sigs = [c[0] for c in cs]; L = np.concatenate([c[1] for c in cs]).round().astype(int); H = np.concatenate([c[2] for c in cs]).round().astype(int)
    return sigs, np.array([L, H - L]), [0]
def drawn(cs):
    """the charstring of contours of the original, which may start anywhere"""
    return charstring.encode(*charstring.starts(*literal(cs)[:2]), 0)
def size(sigs, M, vs=0):
    """the bytes of an outline, as the average of CFF2 and of GLYF with GVAR.  There, a point takes a flag, and each step or delta no byte if it is 0, one, or
    two if it is large; and a header for the outline, for each region, and before and after each gap in the deltas"""
    M = np.asarray(M); P = np.abs(np.diff(M[0], axis=0, prepend=0)); D = np.abs(M[1:]); on = D > 0; gaps = (on[:, 1:] != on[:, :-1]).sum(); n = M.shape[1]
    return (len(charstring.encode(sigs, M, vs)) + 15 + 2 * len(sigs) + n + (P > 0).sum() + (P > 255).sum() + len(D) * (6 + n // 32) + on.sum() + (D > 127).sum() + .7 * gaps) / 2
def weight(cs): return size(*charstring.starts(*literal(cs)[:2]))          # of contours of the original
def rest(g, uses, G): c = {j for u in uses for j in u[0]}; return [G[g][j] for j in range(len(G[g])) if j not in c]          # the contours that no reference draws
def _whole(a):
    now, r, cs = a; return now + (12 + weight(r) if r else 0) >= weight(cs)
def whole(PL, G, ORIG):
    """the composites that take fewer bytes as an outline of their own.  What is left of a composite is a hidden glyph with an offset and side bearings"""
    size = {l: 1 + (i > 127) for i, l in enumerate(PL["lists"])}; axes = {l: [j for j in range(NAX) if l >> j & 1] for l in (0, *size)}; jobs = {}
    for g, us in PL["uses"].items():
        now = sum(refbytes([(u[3][j] if j < len(u[3]) else 0) for j in axes[u[2]]], u[4], size.get(u[2], 0)) for u in us); r = rest(g, us, G)
        if now + (12 + sum(15 + 8 * len(c[1]) for c in r) if r else 0) > .75 * ORIG[g]: jobs[g] = now, r, G[g]          # the others are far from it
    return {g for g, w in zip(jobs, pooled(_whole, list(jobs.values()))) if w}
def part(j): return charstring.encode(*j)
def pooled(f, jobs):
    with get_context("fork").Pool(int(os.environ.get("JOBS", os.cpu_count()))) as p: return p.map(f, jobs, 8)

def widen(font):
    """every variation region list must cover the new axes"""
    def go(x, seen):
        if id(x) in seen: return
        seen.add(id(x))
        if isinstance(x, ot.VarRegionList):
            for r in x.Region:
                for _ in range(NAX): a = ot.VarRegionAxis(); a.StartCoord = a.PeakCoord = a.EndCoord = 0; r.VarRegionAxis.append(a)
            x.RegionAxisCount = 1 + NAX; return
        if hasattr(x, "ensureDecompiled"): x.ensureDecompiled()
        for v in list(vars(x).values()) if hasattr(x, "__dict__") else []:
            for y in v if isinstance(v, list) else [v]:
                if isinstance(y, ot.BaseTable): go(y, seen)
    for t in ("HVAR", "VVAR", "MVAR", "GDEF", "BASE"):
        if t in font:
            tb = font[t].table; vs = getattr(tb, "VarStore", None)
            if vs is not None: go(vs, set())

def place(t): return 3 + 2 * (t[0] != 0) + 2 * (t[1] != 0)

def deltas(tb, attr, order):
    """glyph ID -> delta, for one mapping of HVAR or VVAR; both have a single region"""
    vs = tb.VarStore; m = getattr(tb, attr); assert vs.VarRegionList.RegionCount == 1; out = {}
    for g, n in enumerate(order):
        v = m.mapping.get(n, ot.NO_VARIATION_INDEX) if m else g
        if v == ot.NO_VARIATION_INDEX: continue
        it = vs.VarData[v >> 16].Item
        if (v & 65535) < len(it) and any(it[v & 65535]): out[g] = it[v & 65535][0]
    return out

def remap(tb, maps, order):
    """store each distinct delta once; maps: attribute -> {glyph name: delta}.  Maps end after the last glyph that varies"""
    vals = [0] + sorted({d for m in maps.values() for d in m.values()} - {0}); at = {d: i for i, d in enumerate(vals)}; assert len(vals) < 65535
    vd = ot.VarData(); vd.VarRegionIndex = [0]; vd.VarRegionCount = 1; vd.Item = [[d] for d in vals]; vd.ItemCount = len(vals); vd.calculateNumShorts(); tb.VarStore.VarData = [vd]; tb.VarStore.VarDataCount = 1
    for attr, m in maps.items():
        x = None
        if m or attr.startswith("Adv"): x = ot.VarIdxMap(); x.mapping = {n: at[m.get(n, 0)] for n in order}
        setattr(tb, attr, x)

if __name__ == "__main__":
    src, gl, plan, dst, mapfile = sys.argv[1:6]
    D = pickle.load(open(gl, "rb")); G, ORIG = D["glyphs"], D["bytes"]; PL = pickle.load(open(plan, "rb")); log("loaded")
    f = TTFont(src, lazy=True, recalcBBoxes=False, recalcTimestamp=False); f.cfg[OPTIMIZE_FONT_SPEED] = "speed" in sys.argv[6:]; order = list(f.getGlyphOrder()); NG = len(order)
    gids = {}; comps = []; outline = [None] * NG; TTF = dst.endswith(".ttf"); records = {}; RG = Regions(); stat = collections.Counter(); parts = PL["parts"]; listsize = {l: 1 + (i > 127) for i, l in enumerate(PL["lists"])}; axes = {l: [j for j in range(NAX) if l >> j & 1] for l in (0, *listsize)}
    def gid(key, contours=None):
        if key not in gids: gids[key] = NG + len(comps); outline.append(literal(contours) if contours else component(parts[key], RG)); sigs, M, ids = outline[-1]; comps.append(lit[key] if contours else (sigs, M, RG.vs(ids)))
        return gids[key]
    def name(cs): return "left", *sorted((c[0], c[1].round().astype(int).tobytes(), c[2].round().astype(int).tobytes()) for c in cs)
    left = {}; lit = {}
    for g, pl in PL["uses"].items():
        cov = {j for u in pl for j in u[0]}; r = [j for j in range(len(G[g])) if j not in cov]
        if r: left[g] = r; lit.setdefault(name([G[g][j] for j in r]), [G[g][j] for j in r])
    lit = dict(zip(lit, pooled(drawn, list(lit.values())))); log("outlines left over", len(lit), "bytes", sum(map(len, lit.values())))
    nest = next((a[5:] for a in sys.argv[6:] if a.startswith("nest=")), None); N = pickle.load(open(nest, "rb")) if nest else dict(groups=[], glyphs={}, own=[], kept=whole(PL, G, ORIG)); own = {g: None for g in N["own"]}; kept = {*N["kept"]}; groups = []; best = {}
    def cheapest(A):
        """the axis list with which these values take the fewest bytes"""
        A = tuple(A) + (0,) * (NAX - len(A)); u = sum(1 << j for j, a in enumerate(A) if a)
        if u and A not in best: best[A] = min((l for l in listsize if not u & ~l), key=lambda l: refbytes([A[j] for j in axes[l]], (0, 0), listsize[l]))
        return best[A] if u else 0
    for r in N["groups"]:
        groups.append([(key, cheapest(A), [*A] + [0] * (NAX - len(A)), t, 0, ()) for key, A, t in r])
        for u in groups[-1]: gid(u[0])
    for g, pl in PL["uses"].items():
        if not pl: continue
        if g in kept: stat["kept"] += 1; continue
        use = [(key, l, A, t, refbytes([A[j] for j in axes[l]], t, listsize.get(l, 0)), js) for js, key, l, A, t in ((*u[:3], u[3] + [0] * (NAX - len(u[3])), u[4]) for u in pl)]; rest = [G[g][j] for j in left.get(g, ())]; key = name(rest)
        if nest: was = {(key, tuple(js)): l for js, key, l, _, _ in pl}; d = N["glyphs"][g]; use = [(("group", i), 0, [0] * NAX, (x, y), place((x, y)), M) for (i, x, y), M in zip(d["groups"], d["members"])] + [(k, was[k, js], [*A] + [0] * (NAX - len(A)), t, 0, js) for k, A, t, js in d["refs"]]
        if rest and g in own: own[g] = rest, lit[key]; use.append(("own", 0, [0] * NAX, (0, 0), 3, left[g]))
        elif rest: stat["leftovers"] += key not in gids; gid(key, rest); use.append((key, 0, [0] * NAX, (0, 0), 3, left[g]))
        records[g] = use; stat["composite"] += 1; stat["with leftovers"] += bool(rest); stat["refs"] += len(use)
        for u in use:
            if u[0] != "own" and u[0][0] != "group": gid(u[0])
    # the parts that most references name come first.  VARC takes two bytes for each of their glyph IDs in any case, but with few different first bytes WOFF2 gets smaller
    n = collections.Counter(u[0] for r in [*records.values(), *groups] for u in r); keys = sorted(gids, key=lambda k: -n[k]); old = [gids[k] for k in keys]; comps = [comps[i - NG] for i in old]; outline[NG:] = [outline[i] for i in old]; gids = {k: NG + i for i, k in enumerate(keys)}
    if not TTF: n = collections.Counter(u[1] for pl in PL["uses"].values() for u in pl); comps = RG.fit(comps, [n[k] for k in gids])
    if not TTF: a = [i for i, c in enumerate(comps) if type(c) is tuple]; b = pooled(part, [comps[i] for i in a]); [comps.__setitem__(i, c) for i, c in zip(a, b)]
    log("glyphs", dict(stat), "hidden glyphs", len(comps), *(() if TTF else ("bytes", sum(map(len, comps)))))
    names = ["c%05d" % i for i in range(len(comps))]; gnames = ["g%05d" % i for i in range(len(groups))]; low = N.get("low", len(groups)); assert not set(names + gnames) & set(order); at = {n: g for g, n in enumerate(order + names + gnames)}; assert all(own.values()) and set(own) <= set(records)
    h = TTFont(src, lazy=False, recalcBBoxes=False, recalcTimestamp=False); h.getGlyphOrder(); HW = deltas(h["HVAR"].table, "AdvWidthMap", order); VO = deltas(h["VVAR"].table, "VOrgMap", order); assert not deltas(h["VVAR"].table, "AdvHeightMap", order)
    full, ncs = layout.arrange(h, names + gnames[:low], set(records) - set(own), HW, VO, 8 if TTF else 3)
    if low:                                          # they have no outline, and an ordinary advance: behind the composites that are not 1000 units wide
        full = [n for n in full if at[n] < NG + len(comps)]; ncs -= low; i = ncs; wide = h["hmtx"].metrics
        while wide[full[i]][0] != 1000: i += 1
        full[i:i] = gnames[:low]; assert i + low <= 65536
    full += gnames[low:]
    log("order: outlines", ncs, "of", len(full)); new = [at[n] for n in full]; back = {o: i for i, o in enumerate(new)}
    top = f["CFF2"].cff.topDictIndex[0]; C = top.CharStrings; idx = C.charStringsIndex; gs = f["CFF2"].cff.GlobalSubrs
    for g in range(NG): idx[g]                      # materialise
    fd = copy.copy(top.FDArray[top.FDSelect[max(records, key=lambda g: len(G[g]))]])
    p = PrivateDict(); p.rawDict = {}; p.nominalWidthX = p.defaultWidthX = None; p.vstore = top.FDArray[0].Private.vstore; fd = FontDict(); fd.Private = p; fd.rawDict = {}
    top.FDArray.append(fd); nfd = len(top.FDArray) - 1; sel = [top.FDSelect[g] for g in range(NG)] + [nfd] * len(comps)
    code = {g: own[g][1] if g in own else b"" for g in records}; whole = [g for g in range(NG) if g not in records and G[g]]
    if not TTF: code.update(zip(whole, pooled(drawn, [G[g] for g in whole]))); log("outlines of their own", len(whole), "bytes", sum(len(code[g]) for g in whole), "were", sum(len(idx.items[g].bytecode) for g in whole))
    for g, c in code.items(): idx.items[g] = T2CharString(bytecode=c, private=top.FDArray[sel[g]].Private, globalSubrs=gs)
    idx.items += [T2CharString(bytecode=b"" if TTF else b, private=p, globalSubrs=gs) for b in comps]
    assert all(g in records and g not in own or g >= NG + len(comps) for g in new[ncs:]); idx.items = [idx.items[g] for g in new[:ncs]]; idx.count = ncs; C.charStrings = {n: i for i, n in enumerate(full[:ncs])}
    top.FDSelect.gidArray = [sel[g] for g in new[:ncs]]; top.FDSelect.format = 3 if ncs < 65536 and len(top.FDArray) < 256 else 4; top.numGlyphs = len(full)   # with VARC it only has to cover the CharStrings; FreeType 2.15 lacks format 4
    RG.extend(top.VarStore.otVarStore); f.setGlyphOrder(full); top.charset = full; log("regions", len(RG.idx), "vardata", len(RG.data))
    if TTF:
        for g in range(NG):
            if g not in records and G[g]: outline[g] = literal(G[g])
            if g in own: outline[g] = literal(own[g][0])
        outline += [None] * len(groups)
        if "cubic" not in sys.argv[6:]:
            uses = collections.defaultdict(list)
            for g, use in records.items():
                for u in use:
                    if u[0][0] == "group":
                        for v, js in zip(groups[u[0][1]], u[5]): uses[gid(v[0])].append((g, NAX, v[2], (v[3][0] + u[3][0], v[3][1] + u[3][1]), js))
                    elif u[0] in parts: uses[gid(u[0])].append((g, len(u[2]), u[2], u[3], u[5]))
            uses = {i: u for i, u in uses.items() if u}
            outline = quad.convert(outline, list(RG.idx), uses, G, 2, 1)
        enc, shared = glyf.encode_all([outline[g] and outline[g] + (HW.get(g, 0), VO.get(g, 0)) for g in new], AXES, RG.tents(), "iup" in sys.argv[6:]); shapes = glyf.tables(enc, AXES, shared, ncs)
    # VARC
    v = ot.VARC(); v.Version = 0x00010000; v.Coverage = ot.Coverage(); records.update((NG + len(comps) + i, r) for i, r in enumerate(groups)); call = order + names + gnames; go = sorted(records, key=back.get); v.Coverage.glyphs = [call[g] for g in go]; v.MultiVarStore = None; v.ConditionList = None
    v.AxisIndicesList = ot.AxisIndicesList(); lists = collections.Counter(u[1] for r in records.values() for u in r if u[1]); rank = {k: i for i, (k, _) in enumerate(lists.most_common())}
    v.AxisIndicesList.Item = [[j + 1 for j in axes[k]] for k in rank]; v.VarCompositeGlyphs = ot.VarCompositeGlyphs(); R = v.VarCompositeGlyphs.VarCompositeGlyph = []
    for g in go:
        L = []
        for key, l, A, t, _, _ in records[g]:
            c = ot.VarComponent(); c.glyphName = call[g] if key == "own" else gnames[key[1]] if key[0] == "group" else names[gid(key) - NG]; c.flags = 0
            if t[0]: c.flags |= F.HAVE_TRANSLATE_X; c.transform.translateX = t[0]
            if t[1]: c.flags |= F.HAVE_TRANSLATE_Y; c.transform.translateY = t[1]
            if l: c.axisIndicesIndex = rank[l]; c.axisValues = tuple(A[j] / 16384 for j in axes[l])
            L.append(c)
        R.append(ot.VarCompositeGlyph(L))
    f["VARC"] = newTable("VARC"); f["VARC"].table = v; varc = f["VARC"].compile(f)
    if not TTF: shapes = dict(CFF2=f["CFF2"].compile(f), MAXP=(0x5000).to_bytes(4, "big") + len(full).to_bytes(3, "big"))
    log({t: len(d) for t, d in shapes.items()}, "VARC", len(varc))
    # everything else
    from fontTools.ttLib.reorderGlyphs import reorderGlyphs
    from fontTools.ttLib.tables.DefaultTable import DefaultTable
    def setraw(t, data): x = DefaultTable(t); x.data = bytes(data); h.tables[t] = x
    hm, vm = dict(h["hmtx"].metrics), dict(h["vmtx"].metrics)
    if TTF:                                                              # side bearings belong to the outline in GLYF, not to the composite
        vorg = h["VORG"]; top = lambda n: vorg.VOriginRecords.get(n, vorg.defaultVertOriginY)
        for n, e in zip(full, enc): hm[n] = hm.get(n, (1000, 0))[0], e.xMin; vm[n] = vm.get(n, (1000, 0))[0], top(n) - e.yMax
    for low, up, m in (("hhea", "HHEA", hm), ("vhea", "VHEA", vm)):      # long metrics up to the last glyph that differs from the final one
        a = [m.get(n, (1000, 0)) for n in full]; k = len(a)
        while k > 1 and a[k - 2][0] == a[-1][0]: k -= 1
        setraw(up, f.reader[low][:34] + k.to_bytes(4, "big")); x = np.array(a); setraw(up[0] + "MTX", x[:k].astype(">i2").tobytes() + x[k:, 1].astype(">i2").tobytes()); log(up[0] + "MTX", "long", k, "of", len(a))
    for t in ("CFF2", "maxp", "hhea", "hmtx", "vhea", "vmtx", "DSIG"):
        if t in h: del h[t]
    cm = h["cmap"].tables; h["cmap"].tables = [next(t for t in cm if (t.platformID, t.platEncID) == e) for e in ((0, 5), (3, 10))]; assert [t.format for t in h["cmap"].tables] == [14, 12]
    remap(h["HVAR"].table, {"AdvWidthMap": {order[g]: d for g, d in HW.items()}}, order); remap(h["VVAR"].table, {"AdvHeightMap": {}, "VOrgMap": {order[g]: d for g, d in VO.items()}}, order)
    layout.compact(h, {n: i for i, n in enumerate(full)}); hidden = {*names, *gnames}; reorderGlyphs(h, [n for n in full if n not in hidden]); h.setGlyphOrder(full); widen(h)
    for t in ("HVAR", "VVAR"):
        for x in vars(h[t].table).values():
            if isinstance(x, ot.VarIdxMap): x.mapping.update((n, 0) for n in names + gnames)
    fam = next(n.toUnicode() for n in h["name"].names if n.nameID == 1 and n.langID == 0x409); ps = h["name"].getDebugName(6).split("-")[0]   # own family name, so that both can be installed
    for n in h["name"].names:
        if n.nameID in (1, 3, 4, 6, 16) or n.nameID > 255: n.string = n.toUnicode().replace(fam, fam + " VARClaudia").replace(ps + "-", ps + "VARClaudia-")
    nid = h["name"].addMultilingualName({"en": "Component shape"}, h, mac=False)
    for i in range(NAX):
        x = _f_v_a_r.Axis(); x.axisTag = "C%03d" % i; x.minValue, x.defaultValue, x.maxValue, x.flags, x.axisNameID = -1, 0, 1, 1, nid; h["fvar"].axes.append(x)
        if "avar" in h: h["avar"].segments[x.axisTag] = {}
    for ins in h["fvar"].instances:
        for i in range(NAX): ins.coordinates["C%03d" % i] = 0
    packed = {t: h[t].compile(h) for t in h.keys() if t != "GlyphOrder" and type(h[t]) is not DefaultTable and t != "head"}; hd = f.reader["head"]
    for t, data in packed.items(): setraw(t, data)
    shapes["VARC"] = varc; shapes["head"] = hd[:50] + b"\0\1" + hd[52:] if TTF else hd     # long LOCA offsets
    for t, data in shapes.items(): setraw(t, data)
    if TTF: h.sfntVersion = "\0\1\0\0"
    log({t: (len(f.reader[t]) if t in f.reader else 0, len(d)) for t, d in packed.items() if t in ("cmap", "GSUB", "GPOS", "GDEF", "HVAR", "VVAR", "VORG", "BASE")})
    np.array([back[g] for g in range(NG)], np.uint32).tofile(mapfile); h.save(dst); a, b = os.path.getsize(dst), os.path.getsize(src); log(dst, a, "was", b, "= %.1f%%" % (100 * a / b))
