"""GLYF, GVAR and LOCA tables from integer outlines; used by build.py.

An outline is (signatures, M, regions): one signature per contour ("l" line, "c" cubic, "q" quadratic), and for all points of all
contours M[0] the default positions and M[1:] the deltas of each region.  Contours are cyclic and start on-curve, so
each "l" is one point, each "c" two cubic off-curve points and one on-curve point, and each "q" one off and one on.
Contours are reversed, because TrueType fills to the right of the path and CFF2 to the left.
Renderers move an outline by xMin minus the left side bearing, so the caller must use the returned bounds for HMTX."""
import os, struct, collections, itertools, numpy as np
from multiprocessing import Pool
from quad import LEN
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphCoordinates, flagOnCurve, flagCubic
from fontTools.ttLib.tables._g_v_a_r import compileGlyph_
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.ttLib.tables import ttProgram
Encoded = collections.namedtuple("Encoded", "glyf gvar xMin yMax points contours")
NONE = Encoded(b"", b"", 0, 0, 0, 0)

def pointflags(sigs):
    out = []
    for s in sigs:
        n = sum(LEN[x] for x in s); fl = [flagOnCurve] * n; k = 1
        for x in s:
            if x == "l": k += 1
            elif x == "q": fl[k] = 0; k += 2
            else: fl[k % n] = fl[(k + 1) % n] = flagCubic; k += 3
        assert fl[0] == flagOnCurve; out.append(fl)
    return out

def setup(*a): global AXES, SHARED, SPARSE; AXES, SHARED, SPARSE = a
def encode(job):
    """advance, origin: how much the advance width and the vertical origin change at the bold end"""
    sigs, M, regions, advance, origin, wght = job; fl = pointflags(sigs); at = 0; turn = []
    for f in fl: turn += [at] + list(range(at + len(f) - 1, at, -1)); at += len(f); f[1:] = f[:0:-1]       # keep the start point
    M = M[:, turn]; ends = [e - 1 for e in itertools.accumulate(map(len, fl))]; P = M[0]; assert ends[-1] + 1 == len(P)
    g = Glyph(); g.numberOfContours = len(sigs); g.endPtsOfContours = ends; g.flags = bytearray(itertools.chain(*fl)); g.coordinates = GlyphCoordinates([(int(x), int(y)) for x, y in P]); g.program = ttProgram.Program(); g.program.fromBytecode(b"")
    lo, hi = P.min(0), P.max(0); glyf = struct.pack(">5h", len(sigs), lo[0], lo[1], hi[0], hi[1]) + g.compileCoordinates(extended=True)
    orig = GlyphCoordinates(list(map(tuple, P.tolist())) + [(0, 0)] * 4); T = []
    for r, D in zip(regions, M[1:]):
        ph = [(0, 0), (advance, 0), (0, origin), (0, origin)] if r == wght else [(0, 0)] * 4
        if not D.any() and not any(map(any, ph)): continue
        t = TupleVariation(r, list(map(tuple, D.tolist())) + ph)
        if SPARSE: t.optimize(orig, ends, tolerance=0)      # leave out deltas that follow exactly from their neighbours
        T.append(t)
    return Encoded(glyf, compileGlyph_(3, T, len(orig), AXES, SHARED) if T else b"", int(lo[0]), int(hi[1]), len(P), len(sigs))

def encode_all(jobs, axes, regions, sparse):
    """jobs: one (signatures, M, region ids, advance delta, origin delta) or None per glyph; regions: the (min, peak, max) of each axis by name"""
    tup = [TupleVariation(r, []).compileCoord(axes) for r in regions]; assert len(set(tup)) == len(tup) < 4096; shared = {c: i for i, c in enumerate(tup)}
    wght = regions[0]; todo = [(g, (j[0], j[1], [regions[i] for i in j[2]], j[3], j[4], wght)) for g, j in enumerate(jobs) if j]; out = [NONE] * len(jobs)
    with Pool(int(os.environ.get("JOBS", 12)), setup, (axes, shared, sparse)) as p:
        for (g, _), e in zip(todo, p.imap(encode, (j for _, j in todo), 64)): out[g] = e
    return out, tup

def tables(enc, axes, shared, stored):
    """stored: how many glyphs LOCA and GVAR cover; those after them have no outlines"""
    off = lambda parts: np.cumsum([0] + [len(b) for b in parts]).astype(">u4").tobytes(); n = len(enc); assert not any(e.glyf or e.gvar for e in enc[stored:]); gv = [e.gvar for e in enc[:stored]]; o = off(gv); head = 21
    gvar = struct.pack(">HHHHI", 1, 0, len(axes), len(shared), head + len(o)) + stored.to_bytes(3, "big") + struct.pack(">HI", 1, head + len(o) + sum(map(len, shared))) + o + b"".join(shared) + b"".join(gv)
    maxp = (0x10000).to_bytes(4, "big") + n.to_bytes(3, "big") + struct.pack(">13H", max(e.points for e in enc), max(e.contours for e in enc), 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0)
    return dict(GLYF=b"".join(e.glyf for e in enc), LOCA=off([e.glyf for e in enc[:stored]]), GVAR=gvar, MAXP=maxp)
