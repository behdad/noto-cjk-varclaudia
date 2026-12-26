"""The shortest CFF2 charstrings.

Dynamic programming chooses the operator that draws each segment, and which arguments are blended together: a constant
value inside a blend needs a delta of 0 for every region, but another blend costs two bytes.  Contours are closed by a
line that is not written, so outlines that no part prescribes also choose where each contour starts.

An outline is a list of signatures (l and c for the lines and curves of a contour) and an array M of (1 + regions, points,
2) integers: row 0 is the default, the others are the deltas of the regions."""
import numpy as np
OP = dict(rmoveto=21, hmoveto=22, vmoveto=4, rlineto=5, hlineto=6, vlineto=7, rrcurveto=8, hvcurveto=31, vhcurveto=30, hhcurveto=27, vvcurveto=26, rcurveline=24, rlinecurve=25)
VSINDEX, BLEND, STACK, NEVER = 15, 16, 513, 1e9

def num(v):
    v = int(v)
    if -107 <= v <= 107: return bytes([v + 139])
    if 108 <= v <= 1131: v -= 108; return bytes([(v >> 8) + 247, v & 255])
    if -1131 <= v <= -108: v = -v - 108; return bytes([(v >> 8) + 251, v & 255])
    return b"\x1c" + v.to_bytes(2, "big", signed=True)
def size(v): v = abs(int(v)); return 1 if v <= 107 else 2 if v <= 1131 else 3
class Arg:
    """one argument: its values, bytes alone and in a blend, whether it is constant, and whether it is 0"""
    __slots__ = "v", "alone", "blended", "fixed", "nil"
    def __init__(s, v): s.v = v; s.alone = size(v[0]); s.fixed = not v[1:].any(); s.blended = s.alone + sum(map(size, v[1:])); s.nil = s.fixed and not v[0]
def blend(args, R):
    """the bytes of the arguments of one operator, in the best blends for which the stack has room"""
    n = len(args); best = [0] + [NEVER] * n; back = [None] * (n + 1)
    for i, x in enumerate(args):
        if x.fixed and best[i] + x.alone < best[i + 1]: best[i + 1] = best[i] + x.alone; back[i + 1] = i, False
        c = best[i] + 2
        for j in range(i, n):
            if i + (j - i + 1) * (R + 1) + 1 > STACK: break
            c += args[j].blended
            if c < best[j + 1]: best[j + 1] = c; back[j + 1] = i, True
    cuts = []; b = bytearray()
    while n: i, g = back[n]; cuts.append((i, n, g)); n = i
    for i, j, g in reversed(cuts):
        for x in args[i:j]: b += num(x.v[0])
        if g: b += b"".join(num(v) for x in args[i:j] for v in x.v[1:]) + num(j - i) + bytes([BLEND])
    return bytes(b)

def contour(s, P):
    """-> the first point, the last one written, and the arguments of each segment"""
    n = P.shape[1]; pen = P[:, 0]; k = 1; segs = []
    for q, c in enumerate(s):
        if c == "l" and q == len(s) - 1: break          # the closing line
        p = [P[:, (k + i) % n] for i in range(1 if c == "l" else 3)]; k += len(p); d = [b - a for a, b in zip([pen, *p], p)]; pen = p[-1]
        segs.append([Arg(v[:, i]) for v in d for i in (0, 1)])          # even a line of no length, because other uses of the part may give it one
    return P[:, 0], pen, segs
def move(a, b, R):
    x, y = (Arg(b[:, i] - a[:, i]) for i in (0, 1)); op, v = ("hmoveto", [x]) if y.nil and not x.nil else ("vmoveto", [y]) if x.nil and not y.nil else ("rmoveto", [x, y]); return blend(v, R) + bytes([OP[op]])
def path(segs, R):
    """the shortest operators for the segments of a contour"""
    # A state of the search is what the next segment may continue: the mode of the open operator, or None.  Its value: the cost without and with an
    # open blend, the number of arguments, and the operators so far as a chain (operator, arguments, chain before).
    states = {None: ((0, NEVER), 0, None)}; room = 40 if R > 7 else 48; least = lambda s: min(s[0])
    for A in segs:
        best = min(states.values(), key=least); after = {}
        def go(mode, args, frm=None, name=None):
            """draw the segment with the open operator in mode frm, which may become `name`, or else with a new operator `name`"""
            if frm is None: a, b, n, chain = least(best) + 1, NEVER, 0, (name, args, best[2])
            elif frm not in states or states[frm][1] + len(args) > room: return
            else: (a, b), n, (op, old, before) = states[frm]; chain = name or op, old + args, before
            for x in args: a, b = min(a, b) + x.alone if x.fixed else NEVER, min(a + 2, b) + x.blended
            if mode not in after or min(a, b) < least(after[mode]): after[mode] = (a, b), n + len(args), chain
        if len(A) == 2:
            x, y = A; go("lines", A, name="rlineto"); go("lines", A, "lines"); go(None, A, "curves", "rcurveline")
            if y.nil: go("line v", [x], name="hlineto"); go("line v", [x], "line h")
            if x.nil: go("line h", [y], name="vlineto"); go("line h", [y], "line v")
        else:
            x1, y1, x2, y2, x3, y3 = A; go("curves", A, name="rrcurveto"); go("curves", A, "curves"); go(None, A, "lines", "rlinecurve")
            for op, u, v, p, q in ("hhcurveto", x1, y1, x3, y3), ("vvcurveto", y1, x1, y3, x3):          # starts and ends in the same direction
                if q.nil: go(op, ([] if v.nil else [v]) + [u, x2, y2, p], name=op)
                if q.nil and v.nil: go(op, [u, x2, y2, p], op)
            for op, now, then, u, v, p, q in ("hvcurveto", "curve h", "curve v", x1, y1, y3, x3), ("vhcurveto", "curve v", "curve h", y1, x1, x3, y3):          # turns a corner; the last one may end askew
                if v.nil: a = [u, x2, y2, p] + ([] if q.nil else [q]); go(then if q.nil else None, a, name=op); go(then if q.nil else None, a, now)
        states = after
    chain = min(states.values(), key=least)[2]; out = []
    while chain: op, args, chain = chain; out.append(blend(args, R) + bytes([OP[op]]))
    return b"".join(reversed(out))
def cut(sigs, M):
    o = 0
    for s in sigs: n = sum(1 if x == "l" else 3 for x in s); yield s, M[:, o:o + n]; o += n
def encode(sigs, M, vs):
    R = len(M) - 1; b = num(vs) + bytes([VSINDEX]) if vs else b""; pen = np.zeros((R + 1, 2), int)
    for s, P in cut(sigs, np.asarray(M)): first, last, segs = contour(s, P); b += move(pen, first, R) + path(segs, R); pen = last
    return b
def starts(sigs, M):
    """the same outline with the starting points that give the shortest charstring"""
    R = len(M) - 1; M = np.asarray(M); states = [(0, None, np.zeros((R + 1, 2), int))]
    for s, P in cut(sigs, M):
        w = [1 if x == "l" else 3 for x in s]; at = [sum(w[:k]) for k in range(len(s))]; line = [np.cumsum(P[:2, at[k]] - P[:2, at[k - 1]], 0) for k in range(len(s))]; new = []
        turns = [k for k in range(len(s)) if s[k - 1] == "l" and line[k].any(1).all()] or range(len(s))          # after a line that has a length at both ends of the weight axis: the last line isn't written
        for k in turns: r = s[k:] + s[:k], np.roll(P, -sum(w[:k]), 1); first, last, segs = contour(*r); c, before = min(((q[0] + len(move(q[2], first, R)), i) for i, q in enumerate(states))); new.append((c + len(path(segs, R)), (r, states[before][1]), last))
        states = new
    chain = min(states, key=lambda q: q[0])[1]; out = []
    while chain: r, chain = chain; out.append(r)
    return [s for s, _ in out[::-1]], np.concatenate([P for _, P in out[::-1]], 1)
