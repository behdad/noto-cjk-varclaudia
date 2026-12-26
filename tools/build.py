"""Write the VARC font, with CFF2 outlines if OUT ends in .otf, or cubic GLYF outlines if it ends in .ttf.
usage: build.py ORIGINAL.otf GLYPHS.pkl PLAN.pkl OUT MAP [speed] [iup] [cubic]
MAP receives the new glyph ID of every original glyph, as native uint32s, for the checkers.
speed: compile with fontTools' OPTIMIZE_FONT_SPEED, which writes one run of axis values per component.
iup: leave out GVAR deltas that follow from their neighbours: 1-2% smaller, but 22-40% slower to draw.
cubic: use no quadratic curves in GLYF.

Glyph order: .notdef; glyphs with varying or unusual metrics; other glyphs not 1000 wide; hidden glyphs, for
the parts and for what is left of a kanji outside them; other glyphs with an outline; then composites, those
without a character first, the others by character, and last those that no layout table mentions, which may
pass 64k.  Composites have no outline of their own, so CharStrings ends before them."""
import sys, os, pickle, time, hashlib, copy, collections, numpy as np
from fontTools.ttLib import TTFont, newTable, OPTIMIZE_FONT_SPEED
from fontTools.ttLib.tables import otTables as ot, _f_v_a_r
from fontTools.misc.psCharStrings import T2CharString
from fontTools.cffLib import FontDict, PrivateDict
from fit import rot, refbytes
import glyf, quad
T0 = time.time()
def log(*a): print("[%4.0fs]" % (time.time() - T0), *a, flush=True)
NAX = 16; AXES = ["wght"] + ["C%03d" % i for i in range(NAX)]; F = ot.VarComponentFlags

def num(v):
    v = int(v)
    if -107 <= v <= 107: return bytes([v + 139])
    if 108 <= v <= 1131: v -= 108; return bytes([(v >> 8) + 247, v & 255])
    if -1131 <= v <= -108: v = -v - 108; return bytes([(v >> 8) + 251, v & 255])
    return b"\x1c" + v.to_bytes(2, "big", signed=True)
OP = dict(rmoveto=21, hmoveto=22, vmoveto=4, rlineto=5, hlineto=6, vlineto=7, rrcurveto=8, hvcurveto=31, vhcurveto=30, rcurveline=24, rlinecurve=25)
def charstring(sigs, M, vs):
    """M: (1 + regions, N, 2) ints; row 0 the default outline, others the region deltas; contours are cyclic"""
    cmds = []; pen = np.zeros((len(M), 2), int); o = 0; nz = lambda a: bool(a.any())
    for s in sigs:
        n = sum(1 if x == "l" else 3 for x in s); P = M[:, o:o + n]; o += n; d = P[:, 0] - pen; pen = P[:, 0]; k = 1
        x, y = nz(d[:, 0]), nz(d[:, 1]); cmds.append(("rmoveto", [d[:, 0], d[:, 1]]) if x and y or not (x or y) else ("hmoveto", [d[:, 0]]) if x else ("vmoveto", [d[:, 1]]))
        for q, c in enumerate(s):
            if c == "l":
                if q == len(s) - 1: break
                p = P[:, k % n]; d = p - pen; pen = p; k += 1; x, y = nz(d[:, 0]), nz(d[:, 1])
                if not (x or y): continue
                cmds.append(("rlineto", [d[:, 0], d[:, 1]]) if x and y else ("hlineto", [d[:, 0]]) if x else ("vlineto", [d[:, 1]]))
            else:
                a, b, e = (P[:, (k + i) % n] for i in range(3)); k += 3; u, v, w = a - pen, b - a, e - b; pen = e
                if not nz(u[:, 1]) and not nz(w[:, 0]): cmds.append(("hvcurveto", [u[:, 0], v[:, 0], v[:, 1], w[:, 1]]))
                elif not nz(u[:, 0]) and not nz(w[:, 1]): cmds.append(("vhcurveto", [u[:, 1], v[:, 0], v[:, 1], w[:, 0]]))
                else: cmds.append(("rrcurveto", [u[:, 0], u[:, 1], v[:, 0], v[:, 1], w[:, 0], w[:, 1]]))
    out = []; swap = dict(hlineto="vlineto", vlineto="hlineto", hvcurveto="vhcurveto", vhcurveto="hvcurveto"); last = None
    for op, a in cmds:           # join runs into one operator
        if out and len(out[-1][1]) + len(a) <= 40 and (op == out[-1][0] and op in ("rlineto", "rrcurveto") or last and op == swap.get(last)): out[-1][1].extend(a)
        else: out.append((op, list(a)))
        last = op
    R = len(M) - 1; b = bytearray()
    if vs: b += num(vs) + bytes([15])
    for op, a in out:
        i = 0
        while i < len(a):
            if not a[i][1:].any(): b += num(a[i][0]); i += 1; continue
            j = i
            while j < len(a) and a[j][1:].any() and i + (j - i + 1) * (R + 1) + 1 <= 500: j += 1
            for q in range(i, j): b += num(a[q][0])
            for q in range(i, j):
                for v in a[q][1:]: b += num(v)
            b += num(j - i) + bytes([16]); i = j
        b.append(OP[op])
    return bytes(b)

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
    """signatures, rows and region ids of a part; see charstring()"""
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

def mentioned(font, tags):
    """names of all glyphs that occur anywhere in the given layout tables"""
    names = set(font.getGlyphOrder()); out = set(); seen = set(); st = [font[t].table for t in tags if t in font]
    while st:
        x = st.pop()
        if isinstance(x, str): out.add(x)
        elif isinstance(x, dict): st += list(x) + list(x.values())
        elif isinstance(x, (list, tuple, set)): st += x
        elif type(x).__module__.endswith("otTables") and id(x) not in seen: seen.add(id(x)); getattr(x, "ensureDecompiled", lambda: 0)(); st += vars(x).values()
    return out & names

def arrange(f, order, comps, made, HW, VO):
    """made: the composites -> the new glyph order (names), and how many of the glyphs come before the composites without special metrics"""
    N = len(order); cm = f.getBestCmap(); at = {n: g for g, n in enumerate(order)}; u = {}
    for c in sorted(cm): u.setdefault(at[cm[c]], c)
    hm, vm = f["hmtx"].metrics, f["vmtx"].metrics; fixed = {at[n] for n in mentioned(f, ("GSUB", "GPOS", "GDEF", "BASE"))} | {at[n] for n in f["VORG"].VOriginRecords}
    for t in f["cmap"].tables:
        if t.format == 14: fixed |= {at[n] for l in t.uvsDict.values() for _, n in l if n}
    by = lambda gs: sorted(gs, key=lambda g: (g in u, u.get(g, g))); rest = set(range(1, N)); front = [0]; vorg = {at[n] for n in f["VORG"].VOriginRecords}
    for test in (lambda g: vm[order[g]][0] != 1000, lambda g: g in VO or g in vorg, lambda g: g in HW, lambda g: hm[order[g]][0] != 1000): x = [g for g in rest if test(g)]; front += by(x); rest -= set(x)
    stay = by(rest - made); rest &= made; chars = sorted(cm); can = [g for g in by(rest) if g not in fixed and g in u]; last = len(can) - max(0, N + len(comps) - 65536); best = None; assert last >= 0
    for i in sorted({*range(0, last, max(1, last // 60)), last}):          # how many to move to the end: the fewest runs in cmap
        new = {n: j for j, n in enumerate([order[g] for g in front] + comps + [order[g] for g in stay + by(rest - set(can[i:])) + can[i:]])}; runs = sum(not (c - p == 1 and new[cm[c]] == new[cm[p]] + 1) for p, c in zip([-9] + chars, chars) if p >= 0) + 1
        if best is None or runs < best[0]: best = runs, list(new)
    n = len(front) + len(comps) + len(stay); log("order: special", len(front), "hidden", len(comps), "other outlines", len(stay), "with outlines", n, "of", len(best[1]), "cmap runs", best[0]); return best[1], n

if __name__ == "__main__":
    src, gl, plan, dst, mapfile = sys.argv[1:6]
    D = pickle.load(open(gl, "rb")); G, ORIG = D["glyphs"], D["bytes"]; PL = pickle.load(open(plan, "rb")); log("loaded")
    f = TTFont(src, lazy=True, recalcBBoxes=False, recalcTimestamp=False); f.cfg[OPTIMIZE_FONT_SPEED] = "speed" in sys.argv[6:]; order = list(f.getGlyphOrder()); NG = len(order)
    gids = {}; comps = []; outline = [None] * NG; TTF = dst.endswith(".ttf"); records = {}; RG = Regions(); stat = collections.Counter(); parts = PL["parts"]; size = {l: 1 + (i > 127) for i, l in enumerate(PL["lists"])}; axes = {l: [j for j in range(NAX) if l >> j & 1] for l in (0, *size)}
    def gid(key, contours=None):
        if key not in gids: gids[key] = NG + len(comps); outline.append(literal(contours) if contours else component(parts[key], RG)); sigs, M, ids = outline[-1]; comps.append(charstring(sigs, M, RG.vs(ids)))
        return gids[key]
    for g, pl in PL["uses"].items():
        cov = {j for u in pl for j in u[0]}; use = [(key, l, A, t, refbytes([A[j] for j in axes[l]], t, size.get(l, 0)), js) for js, key, l, A, t in ((*u[:3], u[3] + [0] * (NAX - len(u[3])), u[4]) for u in pl)]; rest = [j for j in range(len(G[g])) if j not in cov]
        left = [G[g][j] for j in rest]; lit = 10 + len(charstring(*literal(left)[:2], 0)) if rest else 0          # with its reference, offset and side bearings
        if not use or sum(u[4] for u in use) + lit >= ORIG[g]: stat["kept"] += 1; continue          # the same choice for both formats
        if rest: key = "left", *sorted((c[0], c[1].round().astype(int).tobytes(), c[2].round().astype(int).tobytes()) for c in left); stat["leftovers"] += key not in gids; stat["leftover bytes"] += (key not in gids) * (lit - 10); gid(key, left); use.append((key, 0, [0] * NAX, (0, 0), 3, rest))
        records[g] = use; stat["composite"] += 1; stat["with leftovers"] += bool(rest); stat["refs"] += len(use)
        for u in use: gid(u[0])
    log("glyphs", dict(stat), "hidden glyphs", len(comps), "bytes", sum(map(len, comps)))
    names = ["c%05d" % i for i in range(len(comps))]; assert not set(names) & set(order); at = {n: g for g, n in enumerate(order + names)}
    h = TTFont(src, lazy=False, recalcBBoxes=False, recalcTimestamp=False); h.getGlyphOrder(); HW = deltas(h["HVAR"].table, "AdvWidthMap", order); VO = deltas(h["VVAR"].table, "VOrgMap", order); assert not deltas(h["VVAR"].table, "AdvHeightMap", order)
    full, ncs = arrange(h, order, names, set(records), HW, VO); new = [at[n] for n in full]; back = {o: i for i, o in enumerate(new)}
    top = f["CFF2"].cff.topDictIndex[0]; C = top.CharStrings; idx = C.charStringsIndex; gs = f["CFF2"].cff.GlobalSubrs
    for g in range(NG): idx[g]                      # materialise
    fd = copy.copy(top.FDArray[top.FDSelect[max(records, key=lambda g: len(G[g]))]])
    p = PrivateDict(); p.rawDict = {}; p.nominalWidthX = p.defaultWidthX = None; p.vstore = top.FDArray[0].Private.vstore; fd = FontDict(); fd.Private = p; fd.rawDict = {}
    top.FDArray.append(fd); nfd = len(top.FDArray) - 1; sel = [top.FDSelect[g] for g in range(NG)] + [nfd] * len(comps)
    for g in records: idx.items[g] = T2CharString(bytecode=b"", private=top.FDArray[sel[g]].Private, globalSubrs=gs)
    idx.items += [T2CharString(bytecode=b, private=p, globalSubrs=gs) for b in comps]
    assert all(g in records for g in new[ncs:]); idx.items = [idx.items[g] for g in new[:ncs]]; idx.count = ncs; C.charStrings = {n: i for i, n in enumerate(full[:ncs])}
    top.FDSelect.gidArray = [sel[g] for g in new[:ncs]]; top.FDSelect.format = 3 if ncs < 65536 and len(top.FDArray) < 256 else 4; top.numGlyphs = len(full)   # with VARC it only has to cover the CharStrings; FreeType 2.15 lacks format 4
    RG.extend(top.VarStore.otVarStore); f.setGlyphOrder(full); top.charset = full; log("regions", len(RG.idx), "vardata", len(RG.data))
    if TTF:
        for g in range(NG):
            if g not in records and G[g]: outline[g] = literal(G[g])
        if "cubic" not in sys.argv[6:]:
            uses = collections.defaultdict(list)
            for g, use in records.items():
                for u in use: uses[gid(u[0])] += [(g, len(u[2]), u[2], u[3], u[5])] if u[0] in parts else []
            uses = {i: u for i, u in uses.items() if u}
            outline = quad.convert(outline, list(RG.idx), uses, G, 2, 1)
        enc, shared = glyf.encode_all([outline[g] and outline[g] + (HW.get(g, 0), VO.get(g, 0)) for g in new], AXES, RG.tents(), "iup" in sys.argv[6:]); shapes = glyf.tables(enc, AXES, shared)
    # VARC
    v = ot.VARC(); v.Version = 0x00010000; v.Coverage = ot.Coverage(); go = sorted(records, key=back.get); v.Coverage.glyphs = [order[g] for g in go]; v.MultiVarStore = None; v.ConditionList = None
    v.AxisIndicesList = ot.AxisIndicesList(); lists = collections.Counter(u[1] for r in records.values() for u in r if u[1]); rank = {k: i for i, (k, _) in enumerate(lists.most_common())}
    v.AxisIndicesList.Item = [[j + 1 for j in axes[k]] for k in rank]; v.VarCompositeGlyphs = ot.VarCompositeGlyphs(); R = v.VarCompositeGlyphs.VarCompositeGlyph = []
    for g in go:
        L = []
        for key, l, A, t, _, _ in records[g]:
            c = ot.VarComponent(); c.glyphName = names[gid(key) - NG]; c.flags = 0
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
    for lk in h["GPOS"].table.LookupList.Lookup:                          # no-op SinglePos without values: reorderGlyphs wants one value per glyph
        for st in lk.SubTable:
            st = getattr(st, "ExtSubTable", st)
            if isinstance(st, ot.SinglePos) and st.Format == 2 and st.ValueFormat == 0: st.Format = 1; st.Value = None; vars(st).pop("ValueCount", None)
    hidden = set(names); reorderGlyphs(h, [n for n in full if n not in hidden]); h.setGlyphOrder(full); widen(h)
    for t in ("HVAR", "VVAR"):
        for x in vars(h[t].table).values():
            if isinstance(x, ot.VarIdxMap): x.mapping.update((n, 0) for n in names)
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
