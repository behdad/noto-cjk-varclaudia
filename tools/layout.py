"""The glyph order, and GSUB and GPOS tables that take less space but do the same; used by build.py.

Glyph order, by zones; in each zone first the glyphs that have a character, in the order of their characters:
 0-2  glyphs with an unusual vertical advance, a varying vertical origin or a varying advance: VMTX, VVAR and HVAR
      list values only up to the last of these
 3    other glyphs with an outline, and the hidden glyphs; CharStrings, LOCA and GVAR end here
 4    composites that are not 1000 units wide, mostly Hangul: HMTX lists advances up to here
 5    other composites
 6    composites that no layout table mentions; these may pass 64k"""
import collections, numpy as np
from fontTools.ttLib.tables import otTables as ot
from fontTools.otlLib import builder
multi = collections.defaultdict

def walk(*st):
    """all tables below the given ones, each once, and all glyph names"""
    st = list(st); seen = set()
    while st:
        x = st.pop()
        if isinstance(x, str): yield x
        elif isinstance(x, dict): st += x; st += x.values()
        elif isinstance(x, (list, tuple)): st += x
        elif isinstance(x, ot.BaseTable) and id(x) not in seen: seen.add(id(x)); x.ensureDecompiled(); yield x; st += vars(x).values()
def names(*x): return {n for n in walk(*x) if isinstance(n, str)}
def sequences(f): return {g for t in f["cmap"].tables if t.format == 14 for l in t.uvsDict.values() for _, g in l if g}      # glyphs of variation sequences

def features(t):
    """one record for all equal features, and no Extension lookups; compiling adds those again if offsets overflow"""
    fr = t.FeatureList.FeatureRecord; ids = {}; to = [ids.setdefault((r.FeatureTag, tuple(r.Feature.LookupListIndex)), len(ids)) for r in fr]; assert not any(r.Feature.FeatureParams for r in fr)
    for x in walk(t):
        if isinstance(x, ot.LangSys):
            x.FeatureIndex = [to[i] for i in x.FeatureIndex]
            if x.ReqFeatureIndex != 0xFFFF: x.ReqFeatureIndex = to[x.ReqFeatureIndex]
        elif isinstance(x, ot.FeatureTableSubstitution):
            new = {to[r.FeatureIndex]: r for r in x.SubstitutionRecord}; assert {i for i, k in enumerate(to) if k in new} == {r.FeatureIndex for r in x.SubstitutionRecord} and all(r.Feature.LookupListIndex == new[to[r.FeatureIndex]].Feature.LookupListIndex for r in x.SubstitutionRecord)
            x.SubstitutionRecord = [new[k] for k in sorted(new)]; x.SubstitutionCount = len(new)
            for k, r in new.items(): r.FeatureIndex = k
    t.FeatureList.FeatureRecord = [fr[to.index(i)] for i in range(len(ids))]; t.FeatureList.FeatureCount = len(ids)
    for l in t.LookupList.Lookup:
        if hasattr(l.SubTable[0], "ExtSubTable"): l.SubTable = [s.ExtSubTable for s in l.SubTable]; l.LookupType = l.SubTable[0].LookupType

def fill(l, subtables): l.SubTable = subtables; l.SubTableCount = len(subtables); return l
def single(mapping): s = ot.SingleSubst(); s.mapping = mapping; return s
def lookup(mapping): l = ot.Lookup(); l.LookupType = 1; l.LookupFlag = 0; return fill(l, [single(mapping)])
def merged(l): return dict(p for s in reversed(l.SubTable) for p in s.mapping.items())      # the first subtable wins

def regional(f, zone, rank):
    """Regional forms in two steps.  Most glyphs have the same form in several languages, so the languages share lookups from
    the Japanese glyph to one regional form.  Where a language needs another form, its own lookup goes on from there.  The
    glyph order puts regional forms of the same case next to each other, so this second step is a few constant offsets.
    zone: glyph -> zone; rank: encoded glyph -> position.  Returns a sorting key for each regional form.
    The regional forms are in the first of the two lookups of each locl feature that has two; the second one stays."""
    t = f["GSUB"].table; lk = t.LookupList.Lookup; old = [r.Feature.LookupListIndex[0] for r in t.FeatureList.FeatureRecord if r.FeatureTag == "locl" and len(r.Feature.LookupListIndex) == 2]
    maps = [merged(lk[k]) for k in old]; n = len(old); first = min(old); assert sorted(old) == list(range(first, first + n)); src = sorted(set().union(*maps), key=rank.__getitem__)
    seen = names([l for i, l in enumerate(lk) if i not in old]) | sequences(f)      # may come from elsewhere: no steps to another form
    uses = collections.Counter(g for j in src for g in {m[j] for m in maps if j in m}); size = collections.Counter(tuple(j in m for m in maps) for j in src); key = {}; one = multi(dict); two = [{} for _ in maps]
    for j in src:
        to = [m.get(j) for m in maps]; forms = list(dict.fromkeys(g for g in to if g)); langs = tuple(g is not None for g in to); k = sum(langs)
        via = next((g for g in forms if g not in rank and uses[g] == 1 and (len(forms) == 1 or g not in seen)), None) if 4 * size[langs] * (k - 1) > 7000 else None      # bytes saved: each lookup costs time
        if via: one[langs][j] = via
        for m, g in zip(two, to):
            if g and g != via: m[via or j] = g
        case = forms.index(via) if via else -1, langs, tuple(forms.index(g) if g else -1 for g in to), tuple(-1 if g in rank else zone[g] for g in forms)
        for i, g in enumerate(forms): key.setdefault(g, (case, i, rank[j]))
    steps = sorted(one, key=lambda s: len(one[s])); new = [lookup(one[s]) for s in steps] + [lookup(m) for m in two]; grow = len(steps); at = {k: [first + i for i, s in enumerate(steps) if s[q]] + [first + grow + q] for q, k in enumerate(old)}
    for g in seen | rank.keys():                     # all glyphs that text can contain at this point
        for k, m in zip(old, maps):
            x = g
            for i in at[k]: x = new[i - first].SubTable[0].mapping.get(x, x)
            assert x == m.get(g, g)
    for x in walk(t):
        if isinstance(x, ot.Feature): x.LookupListIndex = [i for k in x.LookupListIndex for i in at.get(k, [k + grow * (k > first)])]; x.LookupCount = len(x.LookupListIndex)
        elif hasattr(x, "LookupListIndex"): assert x.LookupListIndex not in old; x.LookupListIndex += grow * (x.LookupListIndex > first)
    lk[first:first + n] = new; t.LookupList.LookupCount = len(lk); return key

def places(f, made, HW, VO):
    """the character of each glyph that has one, the last zone where each glyph may stand, and the names that need a glyph ID below 65,536"""
    order = f.getGlyphOrder(); at = {n: g for g, n in enumerate(order)}; hm, vm = f["hmtx"].metrics, f["vmtx"].metrics; cm = {c: at[n] for c, n in f.getBestCmap().items()}; run = {}; main = {}; made = set(made)
    fixed = at.keys() & (names(*(f[t].table for t in ("GSUB", "GPOS", "GDEF", "BASE") if t in f)) | f["VORG"].VOriginRecords.keys() | sequences(f))
    for c in sorted(cm): run[c] = run.get(c - 1, []); run[c].append(c)
    for c, g in sorted(cm.items()):                  # a glyph with several characters goes to the longest row of characters
        if g and (g not in main or len(run[c]) > len(run[main[g]])): main[g] = c
    return main, [next(z for z, x in enumerate((vm[n][0] != 1000, g in VO, g in HW, g not in made, hm[n][0] != 1000, n in fixed or g not in main, True)) if x) for g, n in enumerate(order)], fixed

def arrange(f, hidden, made, HW, VO, offset):
    """Find the glyph order and prepare GSUB for it.  hidden: names of the hidden glyphs; made: the composites; HW, VO: glyphs
    whose advance or vertical origin varies; offset: bytes that a glyph takes in the tables of offsets.  Returns the new order
    (names) and the number of glyphs up to the last outline.
    A glyph away from the neighbours of its character costs cmap one or two groups of 12 bytes, and a composite before the last
    outline costs an offset.  Dynamic programming over the characters finds the cheapest zones; a premium on zone 6 is raised
    until enough glyphs are there."""
    order = f.getGlyphOrder(); N = len(order); at = {n: g for g, n in enumerate(order)}; main, limit, fixed = places(f, made, HW, VO); seq = sorted(main, key=main.get)
    def zones(premium):
        C = [offset + 6, offset + 4, offset + 3, offset + 2, 2, 0, -premium]; cost = [0] * 7; back = []; last = None
        for g in seq:
            c = main[g]; m = min(range(7), key=cost.__getitem__); jump = cost[m] + 12 * (c - 1 == last); last = c
            back.append([z if cost[z] <= jump else m for z in range(7)]); cost = [min(cost[z], jump) + C[z] if z <= limit[g] else 1e9 for z in range(7)]
        z = min(range(7), key=cost.__getitem__); out = {}
        for g, b in zip(reversed(seq), reversed(back)): out[g] = z; z = b[z]
        return out
    lo, hi = 0, 40; zone = None          # 16 was too little for more than 15,000 hidden glyphs
    while hi - lo > .05:
        mid = (lo + hi) / 2; z = zones(mid)
        if N + len(hidden) - list(z.values()).count(6) <= 65536: hi = mid; zone = z
        else: lo = mid
    a, b = zones(lo), zone; lo, hi = 0, len(seq); need = N + len(hidden) - 65536          # the last step of the premium moves many glyphs at once: take it only for as many characters as necessary
    while lo < hi:
        mid = (lo + hi) // 2
        if sum((b if i < mid else a)[g] == 6 for i, g in enumerate(seq)) >= need: hi = mid
        else: lo = mid + 1
    zone = {g: (b if i < hi else a)[g] for i, g in enumerate(seq)}
    zone.update((g, min(limit[g], 5)) for g in range(1, N) if g not in main); zone = {order[g]: z for g, z in zone.items()}
    seq = [order[g] for g in sorted(main, key=lambda g: (zone[order[g]], main[g]))]; rank = {n: i for i, n in enumerate(seq)}
    for t in ("GSUB", "GPOS"): features(f[t].table)
    key = {g: (2, k) for g, k in regional(f, zone, rank).items()}
    for i, l in enumerate(f["GSUB"].table.LookupList.Lookup):          # other variants follow the glyphs they replace
        for a, b in merged(l).items() if l.LookupType == 1 else (): key.setdefault(b, (0, (i, rank.get(a, N + at[a]))))
    seq += sorted(set(zone) - set(rank), key=lambda n: (key.get(n, (1, ())), at[n])); full = [".notdef"]
    for z in range(7):
        full += [n for n in seq if zone[n] == z]
        if z == 3: full += hidden; outlines = len(full)
    new = {n: i for i, n in enumerate(full)}; assert len(new) == len(full) == N + len(hidden) and max(new[n] for n in fixed) < 65536; return full, outlines

def ranges(g): return 1 + sum(b != a + 1 for a, b in zip(g, g[1:]))
def cover(gs, gid): g = sorted(gid[x] for x in gs); return 4 + min(2 * len(g), 6 * ranges(g))      # bytes of a Coverage table

def substitutions(t, gid, big=2000, least=40):
    """Split single substitutions: a constant offset between the glyph IDs needs no list of substitutes, and what several
    lookups have in common is stored once.  Each subtable costs time when shaping, so it must save some bytes, and the largest
    come first.  Big lookups become Extension lookups, which keeps the offsets of the others small."""
    lk = t.LookupList.Lookup; maps = {i: merged(l) for i, l in enumerate(lk) if l.LookupType == 1}; where = multi(list); same = multi(dict); rest = multi(dict); left = multi(dict); subs = multi(list)
    for i, m in maps.items():
        for p in m.items(): where[p if len(m) < big else p + (i,)].append(i)
    for p, s in where.items(): same[tuple(s), gid[p[1]] - gid[p[0]]][p[0]] = p[1]
    def add(m, s, size, other):
        if least + 6 + 2 * len(s) + cover(m, gid) + size * len(m) < 4 * len(m) * len(s): [subs[i].append(single(m)) for i in s]
        else: other()
    for (s, _), m in same.items(): add(m, s, 0, lambda: rest[s].update(m))
    for s, m in rest.items(): add(m, s, 2, lambda: [left[i].update(m) for i in s])
    for i, m in maps.items():
        l = fill(lk[i], sorted(subs[i] + [single(left[i])] * (i in left), key=lambda s: -len(s.mapping))); assert merged(l) == m
        if len(m) >= big:
            l.LookupType = 7
            for k, s in enumerate(l.SubTable): x = l.SubTable[k] = ot.ExtensionSubst(); x.Format = 1; x.ExtSubTable = s

def contexts(t, gid):
    """Old Hangul has two rules for each pair of letters that forms a ligature: do nothing before a final letter, else apply the
    lookup of the ligatures.  Two rules for all letters do the same, because that lookup has just these pairs."""
    for l in t.LookupList.Lookup:
        if l.LookupType != 6 or len(l.SubTable) < 9: continue
        rules = multi(set)
        for s in l.SubTable: (a,), (b,) = (c.glyphs for c in s.InputCoverage); assert s.Format == 3 and not s.BacktrackCoverage; rules[tuple(tuple(c.glyphs) for c in s.LookAheadCoverage), tuple((r.SequenceIndex, r.LookupListIndex) for r in s.SubstLookupRecord)].add((a, b))
        (stop, x), (go, y) = rules.items(); (_, k), = go[1]; lig = {(a, *b.Component) for s in t.LookupList.Lookup[k].SubTable for a, q in s.ligatures.items() for b in q}
        assert not stop[1] and x == y == lig and not {a for a, _ in x} & {b for _, b in x}; two = [l.SubTable[0], l.SubTable[-1]]
        for s in two:
            for c, g in zip(s.InputCoverage, zip(*x)): c.glyphs = sorted(set(g), key=gid.get)
        fill(l, two)

def bare(v): return builder.buildValue({k: x for k, x in vars(v).items() if x} if v else {})      # without zeros, which count for the value format
def val(v): return tuple(sorted((k, x if isinstance(x, int) else (x.StartSize, x.EndSize, x.DeltaFormat)) for k, x in vars(v).items()))
def join(items, cost):
    """Items are tuples whose elements can be added up.  Join two at a time, those that save most, as long as that saves bytes"""
    I = dict(enumerate(items)); C = {i: cost(*x) for i, x in I.items()}; add = lambda a, b: tuple(x + y for x, y in zip(I[a], I[b])); gain = lambda a, b: cost(*add(a, b)) - C[a] - C[b]; G = {(a, b): gain(a, b) for a in I for b in I if a < b}
    while G and min(G.values()) < 0:
        a, b = min(G, key=G.get); C[a] += C.pop(b) + G[a, b]; I[a] = add(a, b); del I[b]
        G = {k: v for k, v in G.items() if a not in k and b not in k}; G.update(((min(a, c), max(a, c)), gain(a, c)) for c in I if c != a)
    return list(I.values())

def adjustments(l, gid):
    """Single adjustments: a subtable has one value for all its glyphs, or one for each"""
    V = {}
    for s in l.SubTable:
        for i, g in enumerate(s.Coverage.glyphs): V.setdefault(g, bare(s.Value if s.Format == 1 or not s.ValueFormat else s.Value[i]))
    V = {g: v for g, v in V.items() if val(v)}; n = collections.Counter(map(val, V.values())); sets = multi(list)
    for g, v in V.items(): k = val(v); sets[k if n[k] > 2 else tuple(x for x, _ in k)].append(g)
    def cost(gs): vs = {val(V[g]) for g in gs}; size = 2 * len({x for v in vs for x, _ in v}); return 8 + cover(gs, gid) + (size if len(vs) == 1 else 2 + size * len(gs))
    fill(l, [builder.buildSinglePosSubtable({g: V[g] for g in gs}, gid) for gs, in sorted(join([(s,) for s in sets.values()], cost), key=lambda x: -len(x[0]))])

def pairs(subtables):
    """(first glyph, second glyph) -> value"""
    out = {}; done = set()
    for s in subtables:
        for i, a in enumerate(s.Coverage.glyphs):
            if a in done: continue
            if s.Format == 1: new = [(r.SecondGlyph, bare(r.Value1)) for r in s.PairSet[i].PairValueRecord]
            else: row = [bare(r.Value1) for r in s.Class1Record[s.ClassDef1.classDefs.get(a, 0)].Class2Record]; new = [(b, row[c]) for b, c in s.ClassDef2.classDefs.items() if val(row[c])]; done.add(a); assert not val(row[0])
            for b, v in new: out.setdefault((a, b), v)
    return out

def kerning(l, gid):
    """Rebuild class kerning from its values.  First glyphs with the same values form a class.  A subtable stores a value for
    each class of first and second glyphs, and the more first classes it has the more second ones it needs: join subtables
    while that saves bytes, and list pairs of glyphs where that is smaller."""
    assert not any(s.ValueFormat2 for s in l.SubTable); old = pairs(l.SubTable); listed, K = (pairs(s for s in l.SubTable if s.Format == f) for f in (1, 2)); size = 2 * len({x for v in K.values() for x, _ in val(v)})
    A, B = (sorted({p[i] for p in K}, key=gid.get) for i in (0, 1)); ids = np.array([gid[b] for b in B]); none = bare(None); table = multi(tuple); num = multi(lambda: int(rng.integers(1 << 60))); rng = np.random.default_rng(1); num[()] = 0
    for a in A: table[tuple(val(K.get((a, b), none)) for b in B)] += a,
    rows = {gs: np.array([num[gs, v] if v else 0 for v in r]) for r, gs in table.items()}; runs = {gs: ranges([gid[g] for g in gs]) for gs in rows}      # a random number for each value in a row: equal sums mean equal columns
    def aslist(x): return sum(4 * len(gs) + 2 + (2 + size) * np.count_nonzero(rows[gs]) for gs in x)
    def cost(x, sums):
        c = sums[sums != 0]; g = ids[sums != 0]; new = (g[1:] != g[:-1] + 1) | (c[1:] != c[:-1]); r = [runs[gs] for gs in x]
        return min(aslist(x), 26 + size * len(x) * (1 + len(np.unique(c))) + cover(sum(x, ()), gid) + 6 * (1 + np.count_nonzero(new)) + 6 * (sum(r) - max(r)))
    subs = []
    for x, sums in join([([gs], r) for gs, r in rows.items()], cost):
        if cost(x, sums) == aslist(x): listed.update({p: v for p, v in K.items() if any(p[0] in gs for gs in x) and p not in listed}); continue
        cols = multi(tuple)
        for b, c in zip(B, sums.tolist()): cols[c] += b,
        subs.append(builder.buildPairPosClassesSubtable({(gs, bs): (K[gs[0], bs[0]], None) for gs in x for c, bs in cols.items() if c and (gs[0], bs[0]) in K}, gid))
    kinds = multi(list)
    for p, v in listed.items(): kinds[tuple(x for x, _ in val(v))].append(p)
    def cost(ps): first = {a for a, _ in ps}; return 12 + cover(first, gid) + 4 * len(first) + (2 + 2 * len({x for p in ps for x, _ in val(listed[p])})) * len(ps)
    fill(l, [builder.buildPairPosGlyphsSubtable({p: (listed[p], None) for p in ps}, gid) for ps, in join([(ps,) for ps in kinds.values()], cost)] + sorted(subs, key=lambda s: -len(s.Coverage.glyphs)))
    clean = lambda P: {p: val(v) for p, v in P.items() if val(v)}; assert clean(pairs(l.SubTable)) == clean(old)

def compact(f, gid):
    """rebuild lookups of GSUB and GPOS for the new glyph IDs"""
    gid = {n: i for n, i in gid.items() if i < 65536}; contexts(f["GSUB"].table, gid); substitutions(f["GSUB"].table, gid)
    for l in f["GPOS"].table.LookupList.Lookup:
        if l.LookupType == 1: adjustments(l, gid)
        if l.LookupType == 2: kerning(l, gid)
