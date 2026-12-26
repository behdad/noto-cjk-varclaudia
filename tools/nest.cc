// The search behind nest.py: which hidden glyphs (groups of coded references) pay for themselves, and with which codes.
//
// Words used here:
//   ref     one reference of the plan: a part, its axis values and translation (the "code"), and the contours it draws in its glyph
//   donor   a list of coded refs at fixed places.  At first every glyph is a donor, with its own refs; later donors have codes that were fitted here
//   link    donor D can draw something in glyph h when it is moved by whole units (dx, dy)
//   block   the smallest exchange within a link: some refs of D that draw exactly the contours of some refs of h.  The parts may differ
//   group   a donor and a set S of its refs: the hidden glyph.  Glyph h can use it over a link if S is a union of blocks of that link
//   use     a group in a glyph.  It saves the bytes of the refs it replaces and costs 3 (or more, see USE), + 2 for each offset coordinate that is not 0
//   low     a group with a glyph ID below 65,536; there is only room for some.  References to the others are two bytes longer
//   box     the coordinates that a code may draw so that no point of any of its users is off by more than the limit
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <memory>
#include <queue>
#include <set>
#include <unordered_map>
#include <vector>
#include <omp.h>
using std::vector; using std::min; using std::max; using std::pair; typedef unsigned __int128 u128; typedef float F;
static const int AX = 16;                                          // axis values per code
static const double EPS = 1e-6;                                    // what the limit may be exceeded by
static u128 bit(int i) { return (u128)1 << i; }
static int popc(u128 m) { return __builtin_popcountll((uint64_t)m) + __builtin_popcountll((uint64_t)(m >> 64)); }
static int low(u128 m) { return (uint64_t)m ? __builtin_ctzll((uint64_t)m) : 64 + __builtin_ctzll((uint64_t)(m >> 64)); }
static int floordiv(int a, int b) { return a >= 0 ? a / b : -((-a + b - 1) / b); }
static int USE = 3;                                                // what a reference to a group counts for; more than its 3 bytes if drawing time counts, too
static int place(int dx, int dy) { return USE + 2 * (dx != 0) + 2 * (dy != 0); }
static bool has(const vector<int> &v, int x) { return std::find(v.begin(), v.end(), x) != v.end(); }
template <class T> static void uniq(vector<T> &v) { std::sort(v.begin(), v.end()); v.erase(std::unique(v.begin(), v.end()), v.end()); }

// ---------------------------------------------------------------- the data
struct Rect { int16_t x0, x1, y0, y1; bool ok() const { return x0 <= x1 && y0 <= y1; } bool has(int x, int y) const { return x0 <= x && x <= x1 && y0 <= y && y <= y1; } };   // offsets that work
static const Rect ANY = {-9999, 9999, -9999, 9999};
static Rect meet(Rect a, Rect b) { return {max(a.x0, b.x0), min(a.x1, b.x1), max(a.y0, b.y0), min(a.y1, b.y1)}; }
struct Code { int A[AX] = {0}, t[2] = {0, 0}, bytes = 0; int size() const { return bytes + 2 * (t[0] != 0) + 2 * (t[1] != 0); } };        // bytes: without the translation
struct DRef { int part; Code c; const double *Y; };                 // Y: what it draws, in the layout of the part's rows
struct Donor { vector<int> refs; int self, home; bool ghost = false; };   // self: the glyph it is, or -1; home: the glyph whose regional forms are also tried at any offset; ghost: no group, only a place to look around
struct Block { u128 d; int val, r0, nr; };                          // donor refs; bytes and list of the glyph's refs
struct Link { int h; int16_t dx, dy; int b0, nb; };
struct Links { vector<Link> L; vector<Block> B; vector<int> R; };
struct Same { int s; Rect o; };                                     // a ref of the same part that a donor ref can draw at the offsets o

struct World {
  int NG, NR, NP; double tol; vector<uint32_t> lists;               // the lists of axes that a reference can set; the index of the first 128 takes one byte
  const int32_t *rg, *rp, *cost, *t, *A; const int64_t *rx;          // ref: glyph, part, bytes, translation, axis values, start of its row
  const int32_t *pstart, *pcptr, *pcsig, *pcoff, *pclen;             // part: its refs; its contours: signature, place in the row, number of points
  const int16_t *X; const double *Y;                                // rows: outlines as they are, and as drawn; for each contour the light points and then the bold ones, x and y in turn
  const int32_t *rotptr, *rot, *gptr, *gref, *lab;                   // signature: the points where it can start; glyph: its refs, its character
  const int32_t *kptr, *P; const double *c, *Dp, *Dn;                // part: axes and outlines
  vector<char> miss; vector<int> rpos, rcs, cref, cnum; vector<int64_t> cptr, dptr; vector<vector<int>> forms;   // ref -> its code draws something else than its outline, place in its glyph, first contour id; contour id -> ref, number in the ref; glyph -> other glyphs of its character
  struct Ent { uint64_t key; int c, rot; }; vector<Ent> grid; vector<uint64_t> gk; vector<int> gs;     // contours by signature and place of a first point
  vector<DRef> dref; vector<Donor> donor; vector<vector<Same>> same; vector<Links> links; vector<std::unique_ptr<double[]>> own; vector<double> Xd; int ghosts = -1; std::set<pair<vector<pair<int, u128>>, vector<int>>> tried;   // Xd: the outlines as numbers of type double; ghosts: the first of the donors that are the outlines of the glyphs; tried: sets of uses and parts that had their turn
  vector<vector<int>> kin, norm; vector<vector<F>> basis;          // part -> parts with the same contours; its coordinates in standard order; orthonormal basis of what its axes and the translation can do
  int nc(int k) const { return pcptr[k + 1] - pcptr[k]; }
  int K(int k) const { return kptr[k + 1] - kptr[k]; }
  int row(int k) const { int l = pcptr[k + 1] - 1; return pcoff[l] + 4 * pclen[l]; }
  int sig(int cid) const { return pcsig[pcptr[rp[cref[cid]]] + cnum[cid]]; }
  const int16_t *pts(int cid) const { int r = cref[cid]; return X + rx[r] + pcoff[pcptr[rp[r]] + cnum[cid]]; }
  void draw(int k, const Code &q, double *y) const { int d = row(k), n = K(k); std::copy(c + cptr[k], c + cptr[k] + d, y); for (int j = 0; j < n; j++) if (q.A[j]) { double z = (double)std::abs(q.A[j]) / P[kptr[k] + j]; const double *D = (q.A[j] > 0 ? Dp : Dn) + dptr[k] + (size_t)j * d; for (int i = 0; i < d; i++) y[i] += z * D[i]; } for (int i = 0; i < d; i += 2) y[i] += q.t[0], y[i + 1] += q.t[1]; }
  int price(const int *A) const;
  int newref(int k, const Code &q) { own.emplace_back(new double[row(k)]); draw(k, q, own.back().get()); dref.push_back({k, q, own.back().get()}); return dref.size() - 1; }
};
// the bytes of axis values as fontTools packs them
static int packed(const int *v, int n) { auto by = [](int x) { return x >= -128 && x <= 127; }; int p = 0, c = 0; while (p < n) { int q = p; if (!v[p]) { while (q < n && !v[q]) q++; c += 1; } else if (by(v[p])) { while (q < n && by(v[q]) && !(v[q] == 0 && q + 1 < n && v[q + 1] == 0)) q++; c += 1 + q - p; } else { while (q < n && v[q] && !(by(v[q]) && q + 1 < n && by(v[q + 1]))) q++; c += 1 + 2 * (q - p); } p = q; } return c; }
static int pricecode(const int *A, const uint32_t *lists, int nl) {             // of a reference without its translation
  int v[AX], n = 0; uint32_t used = 0; for (int i = 0; i < AX; i++) if (A[i]) used |= 1u << i; if (!used) return 3;
  int best = 1000; for (int l = 0; l < nl; l++) if ((lists[l] & used) == used) { n = 0; for (int i = 0; i < AX; i++) if (lists[l] >> i & 1) v[n++] = A[i]; best = min(best, 4 + (l >= 128) + packed(v, n)); } return best; }
int World::price(const int *A) const { return pricecode(A, lists.data(), lists.size()); }

// ---------------------------------------------------------------- what can draw what
static bool whole(double lx, double hx, double ly, double hy, double tol, Rect &o) { double x0 = std::ceil(lx - tol - EPS), x1 = std::floor(hx + tol + EPS), y0 = std::ceil(ly - tol - EPS), y1 = std::floor(hy + tol + EPS); if (x0 > x1 || y0 > y1) return false; o = {(int16_t)x0, (int16_t)x1, (int16_t)y0, (int16_t)y1}; return true; }
// the whole offsets d with |Y + d - X| <= tol at all n points of both masters, when X starts at its point rot
static bool offsets(const double *Y, const int16_t *X, int n, int rot, double tol, Rect &o) {
  double lx = -1e9, hx = 1e9, ly = -1e9, hy = 1e9, w = 2 * tol + 2 * EPS;
  for (int m = 0; m < 2; m++, Y += 2 * n, X += 2 * n) for (int h = 0; h < 2; h++) { int a = h ? n - rot : 0, b = h ? n : n - rot, sh = h ? rot - n : rot; for (int i = a; i < b; i++) { double x = X[2 * (i + sh)] - Y[2 * i], y = X[2 * (i + sh) + 1] - Y[2 * i + 1]; lx = max(lx, x); hx = min(hx, x); ly = max(ly, y); hy = min(hy, y); } if (lx - hx > w || ly - hy > w) return false; }
  return whole(lx, hx, ly, hy, tol, o); }
static bool offsets(const double *Y, const int16_t *X, int d, double tol, Rect &o) {   // whole rows of one part
  double lx = -1e9, hx = 1e9, ly = -1e9, hy = 1e9, w = 2 * tol + 2 * EPS;
  for (int i = 0; i < d; i += 16) { int e = min(d, i + 16); for (int j = i; j < e; j += 2) { double x = X[j] - Y[j], y = X[j + 1] - Y[j + 1]; lx = max(lx, x); hx = min(hx, x); ly = max(ly, y); hy = min(hy, y); } if (lx - hx > w || ly - hy > w) return false; }
  return whole(lx, hx, ly, hy, tol, o); }

// Standard order of the coordinates of a part, so that parts with the same contours can stand in for each other: contours by signature and place, each from its top left point
static void make_kin(World &W) { std::map<vector<int>, vector<int>> by; W.kin.resize(W.NP); W.norm.resize(W.NP); W.basis.resize(W.NP);
  for (int k = 0; k < W.NP; k++) { struct C { int sig, tall; double key; int q, rot; }; vector<C> cs; vector<int> sg; const double *c = W.c + W.cptr[k]; int d = W.row(k), K = W.K(k);
    for (int q = W.pcptr[k]; q < W.pcptr[k + 1]; q++) { const double *z = c + W.pcoff[q]; int n = W.pclen[q], s = W.pcsig[q], br = 0; double b = -1e9, x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9, mx = 0, my = 0; for (int i = 0; i < n; i++) x0 = min(x0, z[2 * i]), x1 = max(x1, z[2 * i]), y0 = min(y0, z[2 * i + 1]), y1 = max(y1, z[2 * i + 1]), mx += z[2 * i] / n, my += z[2 * i + 1] / n;
      for (int u = W.rotptr[s]; u < W.rotptr[s + 1]; u++) { int r = W.rot[u]; double v = z[2 * r + 1] - .3 * z[2 * r]; if (v > b + 1e-6) b = v, br = r; } bool tall = x1 - x0 < y1 - y0; cs.push_back({s, tall, tall ? mx - .1 * my : .1 * mx - my, q, br}); sg.push_back(s); }
    std::stable_sort(cs.begin(), cs.end(), [](const C &a, const C &b) { return a.sig != b.sig ? a.sig < b.sig : a.tall != b.tall ? a.tall < b.tall : a.key < b.key; }); std::sort(sg.begin(), sg.end()); by[sg].push_back(k);
    for (auto &x : cs) for (int h = 0; h < 2; h++) for (int i = 0; i < W.pclen[x.q]; i++) for (int a : {0, 1}) W.norm[k].push_back(W.pcoff[x.q] + 2 * W.pclen[x.q] * h + 2 * ((i + x.rot) % W.pclen[x.q]) + a);
    vector<vector<double>> Q; for (int j = 0; j < K + 2; j++) { vector<double> v(d); for (int i = 0; i < d; i++) v[i] = j < K ? W.Dp[W.dptr[k] + (size_t)j * d + i] - W.Dn[W.dptr[k] + (size_t)j * d + i] : (i & 1) == j - K; double n0 = 0, n1 = 0; for (double x : v) n0 += x * x; for (int t = 0; t < 2; t++) for (auto &q : Q) { double p = 0; for (int i = 0; i < d; i++) p += q[i] * v[i]; for (int i = 0; i < d; i++) v[i] -= p * q[i]; } for (double x : v) n1 += x * x; if (n1 > 1e-6 * n0 && n0 > 0) { for (double &x : v) x /= std::sqrt(n1); Q.push_back(v); } }
    for (auto &q : Q) W.basis[k].insert(W.basis[k].end(), q.begin(), q.end()); }
  for (auto &[s, v] : by) for (int k : v) W.kin[k] = v; }

// refs of the same part, for the donor refs from number `from` on.  exact: only those with the same axis values.  move: also at offsets other than 0
static void same_part(World &W, int from, double tol, bool exact, bool move) {
  int ND = W.dref.size(); W.same.resize(ND); vector<vector<int>> by(W.NP); for (int d = from; d < ND; d++) by[W.dref[d].part].push_back(d); vector<pair<int, int>> jobs; for (int k = 0; k < W.NP; k++) for (int d : by[k]) jobs.push_back({k, d});
  if (exact) { std::map<vector<int>, vector<int>> m; auto key = [](int k, const int *A) { vector<int> v(A, A + AX); v.push_back(k); return v; }; for (int r = 0; r < W.NR; r++) m[key(W.rp[r], W.A + (size_t)AX * r)].push_back(r);
    for (auto [k, d] : jobs) for (int s : m[key(k, W.dref[d].c.A)]) { int dx = W.t[2 * s] - W.dref[d].c.t[0], dy = W.t[2 * s + 1] - W.dref[d].c.t[1]; if (d != s && (move || (!dx && !dy))) W.same[d].push_back({s, {(int16_t)dx, (int16_t)dx, (int16_t)dy, (int16_t)dy}}); } return; }
  struct Key { int p, q; vector<pair<int, int>> v; }; vector<Key> key(W.NP);          // the difference of two coordinates that spreads most, to look only at refs that can match
#pragma omp parallel for schedule(dynamic, 4)
  for (int k = 0; k < W.NP; k++) if (!by[k].empty()) { int m = W.pstart[k + 1] - W.pstart[k], D = W.row(k), st = max(1, m / 200); const int16_t *X = W.X + W.rx[W.pstart[k]]; double bv = -1; Key &q = key[k]; q.p = 0; q.q = 2;
    for (int a = 0; a < D; a++) for (int b = a + 2; b < D; b += 2) { double s = 0, s2 = 0; int n = 0; for (int i = 0; i < m; i += st, n++) { double v = X[(size_t)i * D + a] - X[(size_t)i * D + b]; s += v; s2 += v * v; } double v = s2 / n - s / n * s / n; if (v > bv + 1e-6) bv = v, q.p = a, q.q = b; }
    for (int i = 0; i < m; i++) q.v.push_back({X[(size_t)i * D + q.p] - X[(size_t)i * D + q.q], i}); std::sort(q.v.begin(), q.v.end()); }
#pragma omp parallel for schedule(dynamic, 64)
  for (int j = 0; j < (int)jobs.size(); j++) { auto [k, d] = jobs[j]; int D = W.row(k), base = W.pstart[k]; const double *Y = W.dref[d].Y; const int16_t *X = W.X + W.rx[base]; const Key &q = key[k]; double v = Y[q.p] - Y[q.q], w = 2 * tol + 1e-3; auto &out = W.same[d]; Rect o;
    for (auto it = std::lower_bound(q.v.begin(), q.v.end(), std::make_pair((int)std::floor(v - w), -1)); it != q.v.end() && it->first <= v + w; ++it) if (base + it->second != d && offsets(Y, X + (size_t)it->second * D, D, tol, o) && (move || o.has(0, 0))) out.push_back({base + it->second, o});
    std::sort(out.begin(), out.end(), [](const Same &a, const Same &b) { return a.s < b.s; }); } }

static uint64_t cell(int sig, int x, int y) { return (uint64_t)sig << 40 | (uint64_t)(x + 4096) << 20 | (uint64_t)(y + 4096); }
static void make_grid(World &W) { auto &G = W.grid; for (int c = 0; c < (int)W.cref.size(); c++) { int s = W.sig(c); const int16_t *x = W.pts(c); for (int i = W.rotptr[s]; i < W.rotptr[s + 1]; i++) G.push_back({cell(s, floordiv(x[2 * W.rot[i]], 4), floordiv(x[2 * W.rot[i] + 1], 4)), c, W.rot[i]}); }
  std::sort(G.begin(), G.end(), [](auto &a, auto &b) { return a.key != b.key ? a.key < b.key : a.c != b.c ? a.c < b.c : a.rot < b.rot; }); for (int i = 0; i < (int)G.size(); i++) if (!i || G[i].key != G[i - 1].key) W.gk.push_back(G[i].key), W.gs.push_back(i); W.gs.push_back(G.size()); }

struct Edge { int d; vector<int> J; Rect o; };                      // number of the donor ref; the contours it draws, sorted; at which offsets
static int near0(int a, int b) { return a > 0 ? a : b < 0 ? b : 0; }
// one donor, one glyph: find the offsets at which most can be drawn, and the blocks there
static void linkup(const World &W, int h, const vector<Edge> &es, bool two, Links &out) {
  int n = es.size(); vector<pair<int, int>> cand; bool all0 = true; for (auto &e : es) all0 &= e.o.has(0, 0);
  if (!all0) { if (n <= 14) for (auto &a : es) for (auto &b : es) cand.push_back({near0(a.o.x0, a.o.x1), near0(b.o.y0, b.o.y1)}); else for (auto &a : es) cand.push_back({near0(a.o.x0, a.o.x1), near0(a.o.y0, a.o.y1)}); } cand.push_back({0, 0}); uniq(cand);
  struct C { int dx, dy, gain; vector<Block> B; vector<vector<int>> R; }; vector<C> cs;
  for (auto [dx, dy] : cand) { vector<const Edge *> use; vector<int> cov; for (auto &e : es) if (e.o.has(dx, dy) && (use.empty() || use.back()->d != e.d)) { bool clash = false; for (int c : e.J) clash |= has(cov, c); if (clash) continue; use.push_back(&e); cov.insert(cov.end(), e.J.begin(), e.J.end()); }
    int m = use.size(); if (!m || (two && (dx || dy) && m < 2)) continue; vector<int> comp(m), rr, first; for (int i = 0; i < m; i++) comp[i] = i;      // join donor refs that touch the same ref of the glyph
    for (int i = 0; i < m; i++) for (int c : use[i]->J) { int r = W.cref[c], p = std::find(rr.begin(), rr.end(), r) - rr.begin(); if (p == (int)rr.size()) { rr.push_back(r); first.push_back(i); } else { int a = comp[first[p]], b = comp[i]; if (a != b) for (int &x : comp) if (x == max(a, b)) x = min(a, b); } }
    C c{dx, dy, -place(dx, dy), {}, {}}; int nd = 0;
    for (int i = 0; i < m; i++) if (comp[i] == i) { Block b{0, 0, 0, 0}; int got = 0, want = 0, k = 0; vector<int> R; for (int j = 0; j < m; j++) if (comp[j] == i) b.d |= bit(use[j]->d), got += use[j]->J.size(), k++; for (int p = 0; p < (int)rr.size(); p++) if (comp[first[p]] == i) R.push_back(rr[p]), b.val += W.cost[rr[p]], want += W.nc(W.rp[rr[p]]);
      if (got == want) { std::sort(R.begin(), R.end()); c.B.push_back(b); c.R.push_back(R); c.gain += b.val; nd += k; } }
    if (c.gain > 0 && !(two && (dx || dy) && nd < 2)) cs.push_back(std::move(c)); }
  std::stable_sort(cs.begin(), cs.end(), [](const C &a, const C &b) { return a.gain != b.gain ? a.gain > b.gain : place(a.dx, a.dy) < place(b.dx, b.dy); }); vector<char> keep(cs.size(), 1);
  auto within = [](const C &a, const C &b) { for (size_t i = 0; i < a.B.size(); i++) { bool f = false; for (size_t j = 0; j < b.B.size() && !f; j++) f = a.B[i].d == b.B[j].d && a.R[i] == b.R[j]; if (!f) return false; } return true; };
  for (size_t i = 0; i < cs.size(); i++) { for (size_t j = 0; j < i && keep[i]; j++) if (keep[j] && place(cs[j].dx, cs[j].dy) <= place(cs[i].dx, cs[i].dy) && within(cs[i], cs[j])) keep[i] = 0; if (!keep[i]) continue;
    out.L.push_back({h, (int16_t)cs[i].dx, (int16_t)cs[i].dy, (int)out.B.size(), (int)cs[i].B.size()}); for (size_t j = 0; j < cs[i].B.size(); j++) { Block b = cs[i].B[j]; b.r0 = out.R.size(); b.nr = cs[i].R[j].size(); out.R.insert(out.R.end(), cs[i].R[j].begin(), cs[i].R[j].end()); out.B.push_back(b); } } }

// The links of the donors from number `from` on; same_part() must have run for their refs.  contours: compare contours whatever parts they belong to, in place for all
// glyphs and at any offset between the forms of one character
static void make_links(World &W, int from, double tol, bool contours) {
  int ND = W.donor.size(); W.links.resize(ND);
#pragma omp parallel for schedule(dynamic, 32)
  for (int g = from; g < ND; g++) { const Donor &D = W.donor[g]; Links &out = W.links[g]; int n = D.refs.size(); if (n > 128) continue; std::map<int, vector<Edge>> eh; struct Hit { int h, c; Rect o; };
    auto add = [&](int h, Edge &&e) { std::sort(e.J.begin(), e.J.end()); auto &v = eh[h]; for (auto &x : v) if (x.d == e.d && x.J == e.J) return; v.push_back(std::move(e)); }; auto before = [](const Hit &u, int h) { return u.h < h; };
    vector<int> forms; if (contours) { forms = W.forms[D.home]; if (D.self < 0) forms.push_back(D.home), std::sort(forms.begin(), forms.end()); }
    for (int i = 0; i < n; i++) { int d = D.refs[i], k = W.dref[d].part, nc = W.nc(k); const double *Y = W.dref[d].Y;
      for (auto &s : W.same[d]) { Edge e{i, {}, s.o}; for (int c = 0; c < nc; c++) e.J.push_back(W.rcs[s.s] + c); add(W.rg[s.s], std::move(e)); }
      if (!contours) continue; vector<vector<Hit>> hit(nc); double w = tol + EPS;
      for (int c = 0; c < nc; c++) { int q = W.pcptr[k] + c; const double *y = Y + W.pcoff[q]; int x0 = floordiv(std::ceil(y[0] - w), 4), x1 = floordiv(std::floor(y[0] + w), 4), y0 = floordiv(std::ceil(y[1] - w), 4), y1 = floordiv(std::floor(y[1] + w), 4);
        for (int a = x0; a <= x1; a++) for (int b = y0; b <= y1; b++) { uint64_t key = cell(W.pcsig[q], a, b); int p = std::lower_bound(W.gk.begin(), W.gk.end(), key) - W.gk.begin(); if (p == (int)W.gk.size() || W.gk[p] != key) continue;
          for (int z = W.gs[p]; z < W.gs[p + 1]; z++) { const World::Ent &t = W.grid[z]; int h = W.rg[W.cref[t.c]]; if (h == D.self) continue; if (c) { auto it = std::lower_bound(hit[0].begin(), hit[0].end(), h, before); if (it == hit[0].end() || it->h != h) continue; } Rect o; if (offsets(y, W.pts(t.c), W.pclen[q], t.rot, tol, o) && o.has(0, 0)) hit[c].push_back({h, t.c, o}); } }
        std::sort(hit[c].begin(), hit[c].end(), [](const Hit &a, const Hit &b) { return a.h != b.h ? a.h < b.h : a.c < b.c; }); if (hit[c].empty()) break; }
      if (!hit[nc - 1].empty()) for (size_t z = 0; z < hit[0].size(); z++) { int h = hit[0][z].h; if (z && hit[0][z - 1].h == h) continue; Edge e{i, {}, ANY}; bool ok = true;
        for (int c = 0; c < nc && ok; c++) { ok = false; for (auto it = std::lower_bound(hit[c].begin(), hit[c].end(), h, before); it != hit[c].end() && it->h == h && !ok; ++it) if (!has(e.J, it->c)) e.J.push_back(it->c), e.o = meet(e.o, it->o), ok = true; }
        if (ok) add(h, std::move(e)); }
      for (int h : forms) { vector<vector<Hit>> hs(nc); bool ok = true;
        for (int c = 0; c < nc && ok; c++) { int q = W.pcptr[k] + c, sg = W.pcsig[q]; for (int z = W.gptr[h]; z < W.gptr[h + 1]; z++) { int r = W.gref[z]; for (int cc = W.rcs[r]; cc < W.rcs[r + 1]; cc++) if (W.sig(cc) == sg) for (int u = W.rotptr[sg]; u < W.rotptr[sg + 1]; u++) { Rect o; if (offsets(Y + W.pcoff[q], W.pts(cc), W.pclen[q], W.rot[u], tol, o)) { hs[c].push_back({h, cc, o}); break; } } } ok = !hs[c].empty(); }
        if (!ok) continue; vector<int> pick; auto go = [&](auto &self, int c, Rect o) -> void { if (c == nc) { add(h, Edge{i, pick, o}); return; } for (auto &u : hs[c]) { Rect m = meet(o, u.o); if (!m.ok() || has(pick, u.c)) continue; pick.push_back(u.c); self(self, c + 1, m); pick.pop_back(); } }; go(go, 0, ANY); } }
    if (D.self >= 0) { for (int i = 0; i < n; i++) { int r = W.gref[W.gptr[D.self] + i]; if (W.miss[r]) continue; out.B.push_back({bit(i), W.cost[r], (int)out.R.size(), 1}); out.R.push_back(r); } if (out.B.size()) out.L.push_back({D.self, 0, 0, 0, (int)out.B.size()}); }
    for (auto &[h, es] : eh) { std::stable_sort(es.begin(), es.end(), [](const Edge &a, const Edge &b) { return a.d < b.d; }); linkup(W, h, es, has(forms, h), out); }
    std::stable_sort(out.L.begin(), out.L.end(), [](const Link &a, const Link &b) { return a.h < b.h; }); }          // all links to one glyph stand together
  W.same.clear(); }

// Which contour each contour of the donor refs in S draws when the donor moves by (dx, dy) and replaces the refs R: (contour id, start point) for each donor ref, in the order of its part
typedef vector<vector<pair<int, int>>> Map;
static bool assign(const World &W, const Donor &D, u128 S, int dx, int dy, const vector<int> &R, double tol, Map &J) {
  struct Slot { int ref, c; vector<pair<double, pair<int, int>>> cand; }; vector<Slot> sl; vector<int> pool; for (int r : R) for (int c = W.rcs[r]; c < W.rcs[r + 1]; c++) pool.push_back(c); int nr = 0; J.clear();
  for (u128 m = S; m; m &= m - 1, nr++) { const DRef &Q = W.dref[D.refs[low(m)]]; J.emplace_back(W.nc(Q.part)); for (int c = 0; c < W.nc(Q.part); c++) { Slot x{nr, c, {}}; int q = W.pcptr[Q.part] + c, sg = W.pcsig[q], np = W.pclen[q]; const double *y = Q.Y + W.pcoff[q];
    for (int cc : pool) if (W.sig(cc) == sg) { double b = 1e9; int br = 0; const int16_t *X = W.pts(cc); for (int z = W.rotptr[sg]; z < W.rotptr[sg + 1]; z++) { int rot = W.rot[z]; double e = 0; for (int h = 0; h < 2; h++) for (int i = 0; i < np && e <= tol + EPS; i++) { int j = 2 * np * h + 2 * ((i + rot) % np); e = max(e, max(std::fabs(y[2 * np * h + 2 * i] + dx - X[j]), std::fabs(y[2 * np * h + 2 * i + 1] + dy - X[j + 1]))); } if (e < b) b = e, br = rot; } if (b <= tol + EPS) x.cand.push_back({b, {cc, br}}); }
    if (x.cand.empty()) return false; std::sort(x.cand.begin(), x.cand.end()); sl.push_back(std::move(x)); } }
  if (sl.size() != pool.size()) return false; vector<int> used; int steps = 0; auto go = [&](auto &self, size_t i) -> bool { if (i == sl.size()) return true; if (++steps > 20000) return false; for (auto &[e, v] : sl[i].cand) if (!has(used, v.first)) { used.push_back(v.first); J[sl[i].ref][sl[i].c] = v; if (self(self, i + 1)) return true; used.pop_back(); } return false; }; return go(go, 0); }

// ---------------------------------------------------------------- codes for a box (after ../coder.cc)
struct Box { vector<double> L, U; };
static const int NM = AX + 2, RM = 1024;
struct Mod { int n, R; const F *B[2][NM]; F lo[NM], hi[NM], tol; };   // the atoms: axes, then translation in x and y.  B[0]: per unit of a > 0, B[1]: of a < 0
struct Sol { uint32_t S = 0; F a[NM] = {0}; F e = 1e9; };
struct Wk { alignas(64) F r[RM], d[RM], w[RM], wb[NM][RM], dv[2 * NM][RM], t[RM]; F M[NM][NM], L[NM][NM], g[NM], x[NM]; int id[NM], n = 0; const F *b[NM]; };
static const F *side(const Mod &M, int j, F a) { return M.B[a < 0][j]; }
static F resid(const Mod &M, const F *y, const Sol &s, F *__restrict r) { std::memcpy(r, y, M.R * sizeof(F)); for (int j = 0; j < M.n; j++) if (s.S >> j & 1 && s.a[j] != 0) { const F *__restrict b = side(M, j, s.a[j]); F a = s.a[j]; for (int i = 0; i < M.R; i++) r[i] -= a * b[i]; } F e = 0; for (int i = 0; i < M.R; i++) e = max(e, std::fabs(r[i])); return e; }
static F p16(const F *r, const F *d, F s, F sc, int R) { F e = 0; for (int i = 0; i < R; i++) { F v = (r[i] - s * d[i]) * sc; v *= v; v *= v; v *= v; v *= v; e += v; } return e; }
static bool chol(Wk &k, int n) { for (int i = 0; i < n; i++) for (int j = 0; j <= i; j++) { F s = k.M[i][j]; for (int q = 0; q < j; q++) s -= k.L[i][q] * k.L[j][q]; if (i == j) { if (!(s > 1e-12f)) return false; k.L[i][i] = std::sqrt(s); } else k.L[i][j] = s / k.L[j][j]; } return true; }
static void solve(Wk &k, int n) { F y[NM]; for (int i = 0; i < n; i++) { F s = k.g[i]; for (int q = 0; q < i; q++) s -= k.L[i][q] * y[q]; y[i] = s / k.L[i][i]; } for (int i = n - 1; i >= 0; i--) { F s = y[i]; for (int q = i + 1; q < n; q++) s -= k.L[q][i] * k.x[q]; k.x[i] = s / k.L[i][i]; } }
// lower the worst residual over the reals: least squares with growing weights on the worst rows, |r|^(2^pw)
static F relax(const Mod &M, const F *y, Sol &s, Wk &k, int its, int p0, F stop) {
  F e = resid(M, y, s, k.r), best = e; int R = M.R, same = 0; Sol bs = s;
  for (int it = 0; it < its; it++) { int pw = min(p0 + it / 2, 4), n = 0; F sc = 1 / max(e, 1e-6f);
    if (!pw) for (int i = 0; i < R; i++) k.w[i] = 1; else { for (int i = 0; i < R; i++) { F v = k.r[i] * sc; k.w[i] = v * v; } for (int q = 1; q < pw; q++) for (int i = 0; i < R; i++) k.w[i] *= k.w[i]; for (int i = 0; i < R; i++) k.w[i] += 1e-5f; }
    for (int j = 0; j < M.n; j++) if (s.S >> j & 1) { const F *b = side(M, j, s.a[j]); if (s.a[j] == 0 && j < M.n - 2) { F gp = 0, gn = 0; const F *p = M.B[0][j], *m = M.B[1][j]; for (int i = 0; i < R; i++) { F v = k.w[i] * k.r[i]; gp += v * p[i]; gn += v * m[i]; } if (gp > 0 && M.hi[j] > 0) b = p; else if (gn < 0 && M.lo[j] < 0) b = m; else continue; } F *__restrict o = k.wb[n]; for (int i = 0; i < R; i++) o[i] = k.w[i] * b[i]; k.b[n] = b; k.id[n++] = j; }
    k.n = n; if (!n) break; F tr = 0; for (int i = 0; i < n; i++) { const F *a = k.wb[i]; for (int j = 0; j <= i; j++) { F v = 0; const F *b = k.b[j]; for (int q = 0; q < R; q++) v += a[q] * b[q]; k.M[i][j] = v; } F v = 0; for (int q = 0; q < R; q++) v += a[q] * k.r[q]; k.g[i] = v; tr += k.M[i][i]; }
    for (int i = 0; i < n; i++) k.M[i][i] += 1e-5f * k.M[i][i] + 1e-7f * tr / n + 1e-12f; if (!chol(k, n)) { k.n = 0; break; } solve(k, n); std::memset(k.d, 0, R * sizeof(F)); for (int i = 0; i < n; i++) { F x = k.x[i]; const F *b = k.b[i]; for (int q = 0; q < R; q++) k.d[q] += x * b[q]; }
    F t = 1; if (pw) { F l = 0, h = 1.2f, a = l + .382f * (h - l), b = h - .382f * (h - l), fa = p16(k.r, k.d, a, sc, R), fb = p16(k.r, k.d, b, sc, R); for (int q = 0; q < 7; q++) if (fa < fb) { h = b; b = a; fb = fa; a = l + .382f * (h - l); fa = p16(k.r, k.d, a, sc, R); } else { l = a; a = b; fa = fb; b = h - .382f * (h - l); fb = p16(k.r, k.d, b, sc, R); } t = (l + h) / 2; }
    for (int i = 0; i < n; i++) { int j = k.id[i]; F v = s.a[j] + t * k.x[i]; if (j < M.n - 2 && (k.b[i] == M.B[0][j] ? v < 0 : v > 0)) v = 0; s.a[j] = min(M.hi[j], max(M.lo[j], v)); }
    F e2 = resid(M, y, s, k.r); same = e2 < best * .9995f ? 0 : same + 1; if (e2 < best) best = e2, bs = s; e = e2; if (best <= stop) break; if (same >= 3 && pw >= 3) break; }
  s = bs; s.e = best; return best; }
// whole values: round, then move one or two values at a time while that lowers the sum of 16th powers and the worst residual is above tol
static F integer(const Mod &M, const F *y, Sol &s, Wk &k) {
  int R = M.R, n = 0, id[NM]; for (int j = 0; j < M.n; j++) if (s.S >> j & 1) { s.a[j] = min(M.hi[j], max(M.lo[j], std::rint(s.a[j]))); id[n++] = j; } F e = resid(M, y, s, k.r); if (e <= M.tol) { s.e = e; return e; } static const F zero[RM] = {0}; F cur = p16(k.r, zero, 0, 1, R); bool ok[2 * NM];
  for (int it = 0; it < 40; it++) { F bv = cur * .9999f; int bi = -1, bj = -1;
    for (int i = 0; i < 2 * n; i++) { int j = id[i / 2]; F v = s.a[j] + (i & 1 ? -1 : 1), sa = s.a[j]; ok[i] = v >= M.lo[j] && v <= M.hi[j]; if (!ok[i]) continue; const F *o = side(M, j, sa ? sa : v), *b = side(M, j, v ? v : sa); F *__restrict d = k.dv[i]; for (int q = 0; q < R; q++) d[q] = v * b[q] - sa * o[q]; F v2 = p16(k.r, d, 1, 1, R); if (v2 < bv) bv = v2, bi = i; }
    if (bi < 0) for (int i = 0; i < 2 * n; i++) if (ok[i]) { const F *d = k.dv[i]; for (int q = 0; q < R; q++) k.t[q] = k.r[q] - d[q]; for (int j = i + 2 - (i & 1); j < 2 * n; j++) if (ok[j]) { F v2 = p16(k.t, k.dv[j], 1, 1, R); if (v2 < bv) bv = v2, bi = i, bj = j; } }
    if (bi < 0) break; for (int b : {bi, bj}) if (b >= 0) s.a[id[b / 2]] += b & 1 ? -1 : 1; e = resid(M, y, s, k.r); cur = p16(k.r, zero, 0, 1, R); if (e <= M.tol) break; }
  s.e = e; return e; }
static bool inside(const Box &b, const double *y) { int d = b.L.size(); bool ok = true; for (int i = 0; i < d; i++) ok &= y[i] >= b.L[i] - EPS / 2 && y[i] <= b.U[i] + EPS / 2; return ok; }
struct Fitter { // rows scaled so that the box is [-1, 1]
  const World &W; Wk &k; int part = -1, d = 0, K = 0; Mod M; vector<F> buf; F *y = nullptr; vector<double> z; Fitter(const World &w) : W(w), k(*new (std::align_val_t(64)) Wk) {} ~Fitter() { ::operator delete(&k, std::align_val_t(64)); }
  bool set(int part_, const Box &b) { part = part_; d = W.row(part); K = W.K(part); int R = (d + 15) & ~15; if (R > RM) return false; buf.assign((size_t)R * (2 * NM + 1), 0); y = &buf[0]; M.n = K + 2; M.R = R; vector<double> inv(d); z.resize(d);
    for (int i = 0; i < d; i++) { if (b.L[i] > b.U[i] + EPS) return false; inv[i] = 1 / max((b.U[i] - b.L[i]) / 2, .02); y[i] = ((b.L[i] + b.U[i]) / 2 - W.c[W.cptr[part] + i]) * inv[i]; }
    for (int j = 0; j < K; j++) { F *p = &buf[(size_t)R * (1 + 2 * j)], *n = p + R; const double *Dp = W.Dp + W.dptr[part] + (size_t)j * d, *Dn = W.Dn + W.dptr[part] + (size_t)j * d; double P = W.P[W.kptr[part] + j]; bool hp = false, hn = false; for (int i = 0; i < d; i++) { p[i] = Dp[i] / P * inv[i]; n[i] = -Dn[i] / P * inv[i]; hp |= Dp[i] != 0; hn |= Dn[i] != 0; } M.B[0][j] = p; M.B[1][j] = n; M.hi[j] = hp ? P : 0; M.lo[j] = hn ? -P : 0; }
    for (int a = 0; a < 2; a++) { F *p = &buf[(size_t)R * (1 + 2 * K + 2 * a)]; for (int i = a; i < d; i += 2) p[i] = inv[i]; M.B[0][K + a] = M.B[1][K + a] = p; M.lo[K + a] = -32000; M.hi[K + a] = 32000; } return true; }
  Sol start(const Code &c, bool all) const { Sol s; for (int j = 0; j < K; j++) if (c.A[j] || (all && (M.hi[j] > 0 || M.lo[j] < 0))) s.S |= 1u << j, s.a[j] = c.A[j]; for (int a : {0, 1}) s.S |= 1u << (K + a), s.a[K + a] = c.t[a]; return s; }
  bool take(const Sol &s, const Box &b, Code &c) { c = Code(); for (int j = 0; j < K; j++) if (s.S >> j & 1) c.A[j] = std::lrint(s.a[j]); for (int a : {0, 1}) if (s.S >> (K + a) & 1) c.t[a] = std::lrint(s.a[K + a]); W.draw(part, c, z.data()); c.bytes = W.price(c.A); return inside(b, z.data()); }
  // the cheapest code within the box that dropping axes one by one finds
  bool cheapest(const Box &b, const Code &c0, Code &c) { Sol s = start(c0, true); if (relax(M, y, s, k, 24, 0, 0) > 1.02f) return false; vector<Sol> path{s};
    while (true) { relax(M, y, s, k, 2, 3, 0); int id[NM], n = 0; for (int j = 0; j < K; j++) if (s.S >> j & 1) id[n++] = j; if (!n) break; pair<F, int> c[NM]; int pos[NM]; std::fill(pos, pos + NM, -1); for (int i = 0; i < k.n; i++) pos[k.id[i]] = i;
      for (int u = 0; u < n; u++) { int j = id[u], p = pos[j]; F dm = 0; if (s.a[j] != 0) { if (p < 0) dm = std::fabs(s.a[j]); else { F q[NM] = {0}, v = 0; for (int i = p; i < k.n; i++) { F t = i == p; for (int h = p; h < i; h++) t -= k.L[i][h] * q[h]; q[i] = t / k.L[i][i]; v += q[i] * q[i]; } dm = s.a[j] * s.a[j] / max(v, 1e-20f); } } F w = W.P[W.kptr[part] + j] > 127 ? 1.8f : 1; c[u] = {dm / w / w, j}; } std::sort(c, c + n);
      Sol bs; F bv = 1e9; for (int u = 0; u < min(n, 3); u++) { Sol t = s; int j = c[u].second; t.S &= ~(1u << j); t.a[j] = 0; relax(M, y, t, k, 10, 2, .85f); if (t.e <= 1.005f && t.e < bv) bv = t.e, bs = t; } if (bv > 1e8) break; s = bs; path.push_back(s); }
    M.tol = .999f; bool any = false; Code q; for (int i = (int)path.size() - 1; i >= 0; i--) { if (any && 5 + __builtin_popcount(path[i].S & ((1u << K) - 1)) >= c.bytes) break; Sol t = path[i]; integer(M, y, t, k); if (take(t, b, q) && (!any || q.bytes < c.bytes)) c = q, any = true; } return any; }
};

// ---------------------------------------------------------------- choosing the groups
struct Use { int h, dx, dy, val; vector<int> R; };
struct Group { int donor; u128 S; int cost; bool on; vector<Use> uses; };   // uses: every place where it could be used
struct Search {
  World &W; int fixed, worth; vector<char> cov;                       // bytes of a group besides its references; what a low glyph ID is worth
  vector<Group> G; vector<vector<pair<int, int>>> at, sol; vector<int> best;   // per glyph: all possible uses (group, number), those in force, and what these save
  Search(World &w, int f, int x) : W(w), fixed(f), worth(x), cov(w.NR, 0), at(w.NG), sol(w.NG), best(w.NG, 0) {}
  int id(int n) const { return min(worth, 2 * n); }                   // what the glyph ID of a group with n uses costs
  int code(int g, u128 S) const { int c = 0; const Donor &D = W.donor[g]; for (; S; S &= S - 1) c += W.dref[D.refs[low(S)]].c.size(); return c; }
  // what S saves over one link, -1 if it cannot be used there; free: only where no group covers the refs yet
  int value(const Links &K, const Link &l, u128 S, bool free) const { u128 u = 0; int v = -place(l.dx, l.dy); for (int b = l.b0; b < l.b0 + l.nb; b++) { const Block &B = K.B[b]; if (!(B.d & S)) continue; if (B.d & ~S) return -1; if (free) for (int j = B.r0; j < B.r0 + B.nr; j++) if (cov[K.R[j]]) return -1; u |= B.d; v += B.val; } return u == S && v > 0 ? v : -1; }
  static vector<int> refs(const Links &K, const Link &l, u128 S) { vector<int> o; for (int b = l.b0; b < l.b0 + l.nb; b++) if (K.B[b].d & S) o.insert(o.end(), K.R.begin() + K.B[b].r0, K.R.begin() + K.B[b].r0 + K.B[b].nr); return o; }
  u128 mask(const vector<int> &R) const { u128 m = 0; for (int r : R) m |= bit(W.rpos[r]); return m; }
  static vector<u128> sets(vector<pair<u128, long>> &ms, int T) { // the sets of donor refs worth a try: what single links offer and what two of them have in common
    std::sort(ms.begin(), ms.end()); size_t w = 0; for (size_t i = 0; i < ms.size(); i++) if (w && ms[w - 1].first == ms[i].first) ms[w - 1].second += ms[i].second; else ms[w++] = ms[i]; ms.resize(w); std::stable_sort(ms.begin(), ms.end(), [](auto &x, auto &y) { return x.second > y.second; });
    vector<u128> cs; for (auto &m : ms) cs.push_back(m.first); T = min<int>(ms.size(), T); for (int i = 0; i < T; i++) for (int j = i + 1; j < T; j++) if (ms[i].first & ms[j].first) cs.push_back(ms[i].first & ms[j].first); uniq(cs); return cs; }
  struct Av { int l; u128 M; int v; }; struct Cand { int gain; u128 S; };
  int total(const Links &K, const vector<Av> &a, u128 S, vector<int> *who) const { // over all glyphs, less the glyph ID; a glyph can use the group more than once
    int sum = 0, n = 0; vector<pair<int, int>> v; for (size_t i = 0, j; i < a.size(); i = j) { int h = K.L[a[i].l].h; v.clear(); for (j = i; j < a.size() && K.L[a[j].l].h == h; j++) if (!(S & ~a[j].M)) { int x = value(K, K.L[a[j].l], S, true); if (x > 0) v.push_back({x, a[j].l}); }
      if (v.size() > 1) std::stable_sort(v.begin(), v.end(), [](auto &x, auto &y) { return x.first > y.first; }); u128 got = 0; for (auto [x, l] : v) { if (v.size() > 1) { u128 m = mask(refs(K, K.L[l], S)); if (m & got) continue; got |= m; } sum += x; n++; if (who) who->push_back(l); } } return sum - id(n); }
  Cand evaluate(int g) const { // the best group that this donor offers for refs that no group covers yet
    const Links &K = W.links[g]; Cand bc{0, 0}; int nl = K.L.size(); if (nl < 2 || W.donor[g].ghost) return bc; static thread_local vector<Av> a; static thread_local vector<pair<u128, long>> ms; a.clear(); ms.clear();
    for (int i = 0; i < nl; i++) { const Link &l = K.L[i]; u128 M = 0; int v = -place(l.dx, l.dy); for (int b = l.b0; b < l.b0 + l.nb; b++) { const Block &B = K.B[b]; bool f = true; for (int j = B.r0; j < B.r0 + B.nr && f; j++) f = !cov[K.R[j]]; if (f) M |= B.d, v += B.val; } if (M) a.push_back({i, M, v}), ms.push_back({M, v}); } if (a.size() < 2) return bc;
    for (u128 S : sets(ms, 40)) { long ub = 0; for (auto &x : a) if (!(S & ~x.M)) ub += x.v; int c = code(g, S) + fixed; if (ub - c - id(2) <= bc.gain) continue; int gain = total(K, a, S, nullptr) - c; if (gain > bc.gain || (gain == bc.gain && gain > 0 && S > bc.S)) bc = {gain, S}; }
    return bc; }
  int add(int g, u128 S) { Group q{g, S, code(g, S) + fixed, true, {}}; const Links &K = W.links[g]; for (auto &l : K.L) { int v = value(K, l, S, false); if (v > 0) q.uses.push_back({l.h, l.dx, l.dy, v, refs(K, l, S)}); } int id = G.size(); G.push_back(std::move(q)); for (int u = 0; u < (int)G[id].uses.size(); u++) at[G[id].uses[u].h].push_back({id, u}); return id; }
  int greedy(int cap) { // always the group that saves most; what a donor offers only shrinks, so an old value is an upper bound.  -> number of groups added
    int ND = W.donor.size(), n = 0, now = live(); vector<Cand> c(ND);
#pragma omp parallel for schedule(dynamic, 64)
    for (int g = 0; g < ND; g++) c[g] = evaluate(g);
    std::priority_queue<pair<int, int>> Q; for (int g = 0; g < ND; g++) if (c[g].gain > 0) Q.push({c[g].gain, -g});
    while (!Q.empty() && now < cap) { auto [v, ng] = Q.top(); Q.pop(); int g = -ng; Cand x = evaluate(g); if (x.gain <= 0) continue; if (!Q.empty() && x.gain < Q.top().first) { Q.push({x.gain, ng}); continue; }
      int id = add(g, x.S); const Links &K = W.links[g]; vector<Av> a; for (int i = 0; i < (int)K.L.size(); i++) a.push_back({i, x.S, 0}); vector<int> who; total(K, a, x.S, &who);
      for (int l : who) { const Link &L = K.L[l]; vector<int> R = refs(K, L, x.S); for (int u = 0; u < (int)G[id].uses.size(); u++) { const Use &z = G[id].uses[u]; if (z.h == L.h && z.dx == L.dx && z.dy == L.dy && z.R == R) { sol[L.h].push_back({id, u}); best[L.h] += z.val; for (int r : R) cov[r] = 1; break; } } }
      n++; now++; Cand y = evaluate(g); if (y.gain > 0) Q.push({y.gain, ng}); }
    return n; }
  // The best disjoint uses in glyph h of the groups in force, without group `skip`
  int pack(int h, int skip, vector<pair<int, int>> *out) const {
    struct P { u128 m; int v, g, u; }; static thread_local vector<P> p; p.clear(); if (out) out->clear(); for (auto [g, u] : at[h]) if (G[g].on && g != skip) p.push_back({mask(G[g].uses[u].R), G[g].uses[u].val, g, u}); if (p.empty()) return 0;
    std::sort(p.begin(), p.end(), [](const P &a, const P &b) { int c = popc(a.m), d = popc(b.m); return c != d ? c < d : a.m != b.m ? a.m < b.m : a.v != b.v ? a.v > b.v : a.g != b.g ? a.g < b.g : a.u < b.u; });
    size_t w = 0; for (size_t i = 0; i < p.size(); i++) { bool dom = false; for (size_t j = 0; j < w && !dom; j++) dom = !(p[j].m & ~p[i].m) && p[j].v >= p[i].v; if (!dom) p[w++] = p[i]; } p.resize(w);   // one that needs more refs and saves no more is never needed
    int sum = 0; vector<char> done(p.size(), 0); struct Hs { size_t operator()(u128 x) const { return (uint64_t)x * 0x9E3779B97F4A7C15ull ^ (uint64_t)(x >> 64) * 0xC2B2AE3D27D4EB4Full; } }; struct V { int v, c; };
    for (size_t s = 0; s < p.size(); s++) if (!done[s]) { u128 all = p[s].m; vector<int> q{(int)s}; done[s] = 1; for (bool more = true; more;) { more = false; for (size_t i = 0; i < p.size(); i++) if (!done[i] && (p[i].m & all)) done[i] = 1, all |= p[i].m, q.push_back(i), more = true; }
      if (q.size() == 1) { sum += p[s].v; if (out) out->push_back({p[s].g, p[s].u}); continue; }
      std::sort(q.begin(), q.end(), [&](int a, int b) { return p[a].v != p[b].v ? p[a].v > p[b].v : a < b; }); vector<vector<int>> by(128); for (int i : q) by[low(p[i].m)].push_back(i); std::unordered_map<u128, V, Hs> memo;
      auto trim = [&](u128 rem) { while (rem && by[low(rem)].empty()) rem &= rem - 1; return rem; };
      auto f = [&](auto &self, u128 rem) -> int { rem = trim(rem); if (!rem) return 0; auto it = memo.find(rem); if (it != memo.end()) return it->second.v; int b = low(rem), c = -1, v;     // the lowest ref that is left stays, or goes to a use whose lowest ref it is
        if (memo.size() > 200000) { v = 0; u128 z = rem; for (int i : q) if (!(p[i].m & ~z)) v += p[i].v, z &= ~p[i].m; memo[rem] = {v, -2}; return v; }
        v = self(self, rem & (rem - 1)); for (int i : by[b]) if (!(p[i].m & ~rem)) { int x = p[i].v + self(self, rem & ~p[i].m); if (x > v) v = x, c = i; } memo[rem] = {v, c}; return v; };
      sum += f(f, all); if (out) { u128 rem = trim(all); while (rem) { V x = memo[rem]; if (x.c == -2) { for (int i : q) if (!(p[i].m & ~rem)) out->push_back({p[i].g, p[i].u}), rem &= ~p[i].m; break; } if (x.c < 0) rem &= rem - 1; else out->push_back({p[x.c].g, p[x.c].u}), rem &= ~p[x.c].m; rem = trim(rem); } } }
    return sum; }
  void settle(int h) { best[h] = pack(h, -1, &sol[h]); }
  void settle_all() {
#pragma omp parallel for schedule(dynamic, 64)
    for (int h = 0; h < W.NG; h++) settle(h);
    mark(); }
  void mark() { std::fill(cov.begin(), cov.end(), 0); for (int h = 0; h < W.NG; h++) for (auto [g, u] : sol[h]) for (int r : G[g].uses[u].R) cov[r] = 1; }
  vector<int> uses() const { vector<int> n(G.size(), 0); for (auto &s : sol) for (auto [g, u] : s) n[g]++; return n; }
  long net() const { long s = 0; auto n = uses(); for (int b : best) s += b; for (size_t g = 0; g < G.size(); g++) if (G[g].on) s -= G[g].cost + id(n[g]); return s; }
  int lows() const { int k = 0; for (int n : uses()) k += 2 * n > worth; return k; }      // groups for which a low glyph ID pays
  int live() const { int n = 0; for (auto &g : G) n += g.on; return n; }
  vector<int> users(int g) const { vector<int> o; for (auto &u : G[g].uses) if (std::any_of(sol[u.h].begin(), sol[u.h].end(), [&](auto &x) { return x.first == g; })) o.push_back(u.h); uniq(o); return o; }
  int loss(int g) const { int s = 0, n = 0; for (int h : users(g)) { s += best[h] - pack(h, g, nullptr); for (auto &x : sol[h]) n += x.first == g; } return s - G[g].cost - id(n); }      // how much worse it is without group g
  int remove(int g) { vector<int> us = users(g); G[g].on = false; for (int h : us) settle(h); return 1; }
  int drop() { int NQ = G.size(), n = 0; vector<int> l(NQ, 1);
#pragma omp parallel for schedule(dynamic, 32)
    for (int g = 0; g < NQ; g++) if (G[g].on) l[g] = loss(g);
    std::priority_queue<pair<int, int>, vector<pair<int, int>>, std::greater<>> Q; for (int g = 0; g < NQ; g++) if (l[g] <= 0) Q.push({l[g], g});
    while (!Q.empty()) { auto [v, g] = Q.top(); Q.pop(); if (!G[g].on) continue; int x = loss(g); if (x > 0) continue; if (x > v) Q.push({x, g}); else n += remove(g); } return n; }
  struct Cur { u128 m; int v, share, g; };                            // the uses in force in each glyph: refs, value, and their share of the cost of the group, which is saved if all its uses go
  vector<vector<Cur>> current() const { vector<vector<Cur>> c(W.NG); auto n = uses(); for (int h = 0; h < W.NG; h++) for (auto [g, u] : sol[h]) c[h].push_back({mask(G[g].uses[u].R), G[g].uses[u].val, (G[g].cost + id(n[g])) / n[g], g}); return c; }
  static int margin(const vector<Cur> &c, u128 m, int v, int but) { for (auto &x : c) if (x.m & m && x.g != but) v -= x.v - x.share; return v; }   // what a use of the refs m would save on top of those in force, except group `but`
  // Add a group where it pays although some of its users have to give up others for it; then drop the groups that no longer pay.  -> number of groups added
  int swap_round(int cap) {
    int ND = W.donor.size(); auto cur = current(); struct T { int est, g; u128 S; }; vector<vector<T>> tops(ND);
#pragma omp parallel for schedule(dynamic, 64)
    for (int g = 0; g < ND; g++) { const Links &K = W.links[g]; int nl = K.L.size(); if (nl < 2 || W.donor[g].ghost) continue; vector<pair<u128, long>> ms; vector<u128> full(nl); for (int i = 0; i < nl; i++) { const Link &l = K.L[i]; int v = -place(l.dx, l.dy); u128 M = 0; for (int b = l.b0; b < l.b0 + l.nb; b++) M |= K.B[b].d, v += K.B[b].val; full[i] = M; ms.push_back({M, v}); }
      auto &top = tops[g]; for (u128 S : sets(ms, 24)) { long ub = 0; int c = code(g, S) + fixed + id(2); for (int i = 0; i < nl; i++) if (!(S & ~full[i])) { const Link &l = K.L[i]; ub -= place(l.dx, l.dy); for (int b = l.b0; b < l.b0 + l.nb; b++) if (K.B[b].d & S) ub += K.B[b].val; } if (ub <= c) continue;
        long est = -c; int lh = -1, bv = 0; for (int i = 0; i <= nl; i++) { int h = i < nl ? K.L[i].h : -2; if (h != lh) est += bv, bv = 0, lh = h; if (i == nl || (S & ~full[i])) continue; int v = value(K, K.L[i], S, false); if (v < 0) continue; u128 m = mask(refs(K, K.L[i], S)); for (auto &x : cur[h]) if (x.m & m) v -= x.v; bv = max(bv, v); }
        if (est > -c / 3) { top.push_back({(int)est, g, S}); std::stable_sort(top.begin(), top.end(), [](const T &a, const T &b) { return a.est > b.est; }); if (top.size() > 4) top.pop_back(); } } }
    vector<T> all; for (auto &t : tops) all.insert(all.end(), t.begin(), t.end()); std::stable_sort(all.begin(), all.end(), [](const T &a, const T &b) { return a.est > b.est; }); int n = 0, now = live(); std::map<pair<int, u128>, int> have; for (auto &g : G) if (g.on) have[{g.donor, g.S}] = 1;
    for (auto &t : all) { if (now >= cap) break; if (have.count({t.g, t.S})) continue; int id = add(t.g, t.S); long gain = -G[id].cost; vector<int> hs; for (auto &u : G[id].uses) hs.push_back(u.h); uniq(hs); struct Nw { int h, v; vector<pair<int, int>> s; }; vector<Nw> nw; vector<pair<int, int>> tmp;
      int m = 0; for (int h : hs) { int v = pack(h, -1, &tmp); if (v > best[h]) { gain += v - best[h], nw.push_back({h, v, tmp}); for (auto &x : tmp) m += x.first == id; } }
      if (gain - this->id(m) <= 0) { for (int h : hs) while (!at[h].empty() && at[h].back().first == id) at[h].pop_back(); G.pop_back(); continue; }
      vector<int> hit; for (auto &x : nw) { for (auto &z : sol[x.h]) hit.push_back(z.first); sol[x.h] = x.s; best[x.h] = x.v; } n++; now++; uniq(hit); for (int g : hit) if (G[g].on && loss(g) <= 0) now -= remove(g); }
    return n; }
  void run(int cap, int swaps) { greedy(cap); for (int r = 0; r < 3; r++) { settle_all(); drop(); mark(); long was = net(); greedy(cap); if (net() - was < 100) break; } settle_all(); drop(); for (int r = 0; r < swaps; r++) { long was = net(); swap_round(cap); drop(); if (net() - was < 100) break; } mark(); }
};

// ---------------------------------------------------------------- better codes: new donors
static Box openbox(int d) { return {vector<double>(d, -1e9), vector<double>(d, 1e9)}; }
struct NewDonor { int home; vector<int> part; vector<Code> c; };
static int install(World &W, vector<vector<NewDonor>> &nd) { int n = 0; for (auto &v : nd) for (auto &x : v) { Donor D{{}, -1, x.home}; for (size_t i = 0; i < x.part.size(); i++) D.refs.push_back(W.newref(x.part[i], x.c[i])); W.donor.push_back(std::move(D)); n++; } return n; }

// Codes for several outlines at once.  Around every glyph and every group in force, look for the outlines that come close, choose those that save most among the sets that one
// code can serve (any two of them differ by less than twice the limit at every point), and fit the codes to the middle.
struct Proposer {
  World &W; Search &S; double loose; int more; vector<vector<Search::Cur>> cur; vector<int> from, but; Proposer(World &w, Search &s, double l, int more) : W(w), S(s), loose(l), more(more), cur(s.current()) {}      // from: the donors to look around; but: the group each of them is, or -1
  struct Plan { int i; u128 S; long gain; pair<vector<pair<int, u128>>, vector<int>> key; };                  // key: glyphs with the refs that are replaced; the parts and the bytes of the codes to start from
  struct Cand { int w, l; u128 m; vector<const int16_t *> z; };       // a use that could join: what it saves, its link, its refs, the coordinates that each donor ref in S has to draw
  struct Place { const World &W; const Donor &D; const Links &K; double tol; std::map<pair<int, int>, vector<int16_t>> at;      // (link, donor ref) -> those coordinates
    const int16_t *get(int l, int q) { auto it = at.find({l, q}); if (it != at.end()) return it->second.empty() ? nullptr : it->second.data(); const Link &L = K.L[l];
      for (int b = L.b0; b < L.b0 + L.nb; b++) { const Block &B = K.B[b]; if (!(B.d >> q & 1)) continue; Map J; vector<int> R(K.R.begin() + B.r0, K.R.begin() + B.r0 + B.nr); bool ok = assign(W, D, B.d, L.dx, L.dy, R, tol, J); int n = 0;
        for (u128 m = B.d; m; m &= m - 1, n++) { int d = low(m), k = W.dref[D.refs[d]].part; vector<int16_t> z(ok ? W.row(k) : 0); if (ok) for (int c = 0; c < W.nc(k); c++) { auto [cc, rot] = J[n][c]; int e = W.pcptr[k] + c, np = W.pclen[e]; const int16_t *X = W.pts(cc); int16_t *o = &z[W.pcoff[e]]; for (int h = 0; h < 2; h++) for (int p = 0; p < np; p++) { int j = 2 * np * h + 2 * (p + rot < np ? p + rot : p + rot - np); *o++ = X[j] - L.dx; *o++ = X[j + 1] - L.dy; } } at[{l, d}] = std::move(z); } }
      auto &z = at[{l, q}]; return z.empty() ? nullptr : z.data(); } };
  static int apart(const int16_t *a, const int16_t *b, int d) { int e = 0; for (int i = 0; i < d; i++) e = max(e, std::abs(a[i] - b[i])); return e; }
  // the heaviest set of candidates of which any two are compatible
  struct Clique { int n; const uint64_t *ok; const int *w; long best = 0; uint64_t set = 0; int steps = 0; void go(uint64_t in, uint64_t c, long v, long rest) { if (v > best) best = v, set = in; while (c) { if (v + rest <= best || ++steps > 4000) return; int i = __builtin_ctzll(c); uint64_t b = 1ull << i, x = c & ok[i]; long r = 0; for (uint64_t y = x; y; y &= y - 1) r += w[__builtin_ctzll(y)]; go(in | b, x, v + w[i], r); if (x == (c & ~b)) return; c &= ~b; rest -= w[i]; } } };
  vector<Cand> candidates(int i, u128 S0, Place &P, const vector<Search::Av> &a) const { const Links &K = W.links[from[i]]; vector<Cand> cs; for (auto &x : a) if (!(S0 & ~x.M)) { const Link &L = K.L[x.l]; int v = S.value(K, L, S0, false); if (v < 0) continue; u128 m = S.mask(Search::refs(K, L, S0)); v = Search::margin(cur[L.h], m, v, but[i]); if (v > 0) cs.push_back({v, x.l, m, {}}); }
    std::stable_sort(cs.begin(), cs.end(), [](const Cand &a, const Cand &b) { return a.w > b.w; }); if (cs.size() > 64) cs.resize(64); size_t n = 0; for (auto &c : cs) { bool ok = true; for (u128 q = S0; q && ok; q &= q - 1) { c.z.push_back(P.get(c.l, low(q))); ok = c.z.back(); } if (ok && &cs[n] != &c) cs[n] = std::move(c); n += ok; } cs.resize(n); return cs; }
  // lim: how far apart the outlines may be, for each donor ref in S
  long choose(int i, u128 S0, const vector<Cand> &cs, const vector<int> &lim, vector<int> &in) const { const Donor &D = W.donor[from[i]]; const Links &K = W.links[from[i]]; int n = cs.size(); vector<uint64_t> ok(n, 0); vector<int> w(n); vector<int> len; for (u128 q = S0; q; q &= q - 1) len.push_back(W.row(W.dref[D.refs[low(q)]].part));
    for (int x = 0; x < n; x++) { w[x] = cs[x].w; for (int y = x + 1; y < n; y++) { bool c = K.L[cs[x].l].h != K.L[cs[y].l].h || !(cs[x].m & cs[y].m); for (size_t q = 0; q < len.size() && c; q++) c = apart(cs[x].z[q], cs[y].z[q], len[q]) <= lim[q]; if (c) ok[x] |= 1ull << y, ok[y] |= 1ull << x; } }
    Clique c{n, ok.data(), w.data()}; long all = 0; for (int v : w) all += v; c.go(0, n == 64 ? ~0ull : (1ull << n) - 1, 0, all); in.clear(); for (int x = 0; x < n; x++) if (c.set >> x & 1) in.push_back(x); return c.best; }
  vector<Search::Av> avail(int i) const { const Links &K = W.links[from[i]]; vector<Search::Av> a; for (int l = 0; l < (int)K.L.size(); l++) { const Link &L = K.L[l]; u128 M = 0; int v = -place(L.dx, L.dy); for (int b = L.b0; b < L.b0 + L.nb; b++) M |= K.B[b].d, v += K.B[b].val; if (v > 0) a.push_back({l, M, v}); } return a; }
  void plan(int i, vector<Plan> &out) const { const Donor &D = W.donor[from[i]]; const Links &K = W.links[from[i]]; vector<Search::Av> a = avail(i); if (a.size() < 2) return; Place P{W, D, K, loose, {}}; vector<pair<u128, long>> ms; for (auto &x : a) { int v = Search::margin(cur[K.L[x.l].h], S.mask(Search::refs(K, K.L[x.l], x.M)), x.v, but[i]); if (v > 0) ms.push_back({x.M, v}); }
    struct T { long ub; u128 S; }; vector<T> ts; for (u128 S0 : Search::sets(ms, 16)) { long ub = -S.code(from[i], S0) - S.fixed - S.id(2); int lh = -1, bv = 0; for (auto &x : a) if (!(S0 & ~x.M)) { const Link &L = K.L[x.l]; int v = S.value(K, L, S0, false); if (v < 0) continue; v = Search::margin(cur[L.h], S.mask(Search::refs(K, L, S0)), v, but[i]); if (L.h != lh) ub += bv, bv = 0, lh = L.h; bv = max(bv, v); } ub += bv; if (ub > 0) ts.push_back({ub, S0}); }
    std::stable_sort(ts.begin(), ts.end(), [](const T &a, const T &b) { return a.ub > b.ub; }); vector<Plan> ps; long top = 0; int tries = 0;
    for (auto &t : ts) { if (4 * t.ub <= top || ++tries > 8) break; vector<Cand> cs = candidates(i, t.S, P, a); if (cs.size() < 2) continue; vector<int> in; long g = choose(i, t.S, cs, vector<int>(popc(t.S), 3), in) - S.code(from[i], t.S) - S.fixed - S.id(in.size()); if (g <= 0 || in.size() < 2) continue; Plan p{i, t.S, g, {}}; for (int x : in) p.key.first.push_back({K.L[cs[x].l].h, cs[x].m}); std::sort(p.key.first.begin(), p.key.first.end()); for (u128 q = t.S; q; q &= q - 1) p.key.second.push_back(W.dref[D.refs[low(q)]].part); p.key.second.push_back(S.code(from[i], t.S)); top = max(top, g); ps.push_back(std::move(p)); }
    std::stable_sort(ps.begin(), ps.end(), [](const Plan &a, const Plan &b) { return a.gain > b.gain; }); int n = 0; u128 used = 0; for (auto &p : ps) if (!(p.S & used) || ++n <= 8) used |= p.S, out.push_back(std::move(p)); }
  // the cheapest code for a box that the part k, or another one with the same contours, has -> part, or -1
  int code(Fitter &f, int k, const Box &b, const Code &c0, Code &c, int more) const { int d = W.row(k), best = -1; Code q; if (f.set(k, b) && f.cheapest(b, c0, q)) c = q, best = k; if (more < 1 || W.kin[k].size() < 2) return best; const vector<int> &na = W.norm[k]; vector<F> mid(d), v(d); for (int i = 0; i < d; i++) mid[i] = (b.L[na[i]] + b.U[na[i]]) / 2; vector<pair<F, int>> rk;
    for (int o : W.kin[k]) if (o != k) { const vector<int> &no = W.norm[o]; const double *base = W.c + W.cptr[o]; F e = 0; for (int i = 0; i < d; i++) { F x = mid[i] - base[no[i]]; v[no[i]] = x; e += x * x; } int n = W.basis[o].size() / d; for (int j = 0; j < n; j++) { const F *u = &W.basis[o][(size_t)j * d]; F p = 0; for (int i = 0; i < d; i++) p += u[i] * v[i]; e -= p * p; } if (e < 4 * d) rk.push_back({e, o}); }
    std::sort(rk.begin(), rk.end()); if ((int)rk.size() > more) rk.resize(more); for (auto [e, o] : rk) { const vector<int> &no = W.norm[o]; Box t = openbox(d); for (int i = 0; i < d; i++) t.L[no[i]] = b.L[na[i]], t.U[no[i]] = b.U[na[i]]; if (f.set(o, t) && f.cheapest(t, Code(), q) && (best < 0 || q.size() < c.size())) c = q, best = o; } return best; }
  bool fit(Fitter &f, const Plan &p, vector<NewDonor> &nd) const { int i = p.i; const Donor &D = W.donor[from[i]]; const Links &K = W.links[from[i]]; Place P{W, D, K, loose, {}}; vector<Cand> cs = candidates(i, p.S, P, avail(i)); vector<int> rs, in; for (u128 q = p.S; q; q &= q - 1) rs.push_back(D.refs[low(q)]); int n = rs.size(); vector<int> lim(n, 3), part(n); vector<Code> to(n);
    while (true) { long g = choose(i, p.S, cs, lim, in), bytes = S.fixed + S.id(in.size()); if (in.size() < 2 || g <= bytes) return false; bool bad = false, fresh = false;
      for (int q = 0; q < n && !bad; q++) { const DRef &R = W.dref[rs[q]]; int d = W.row(R.part); Box b = openbox(d); for (int x : in) for (int j = 0; j < d; j++) { double z = cs[x].z[q][j]; b.L[j] = max(b.L[j], z - W.tol); b.U[j] = min(b.U[j], z + W.tol); }
        vector<double> y(d); W.draw(R.part, R.c, y.data()); bool old = inside(b, y.data()); part[q] = code(f, R.part, b, R.c, to[q], more); if (part[q] >= 0 && (!old || to[q].size() < R.c.size())) fresh = true; else if (old) to[q] = R.c, part[q] = R.part; else bad = true, lim[q]--; bytes += to[q].size(); }
      if (!bad) { if (!fresh) return false; if (g <= bytes) return false; break; } if (*std::min_element(lim.begin(), lim.end()) < 0) return false; }
    nd.push_back({D.home, part, to}); return true; }
  void run(vector<vector<NewDonor>> &nd) {
    if (W.ghosts < 0) { W.ghosts = W.donor.size(); W.Xd.assign(W.X, W.X + W.rx[W.NR - 1] + W.row(W.rp[W.NR - 1])); int d = W.dref.size(); for (int g = 0; g < W.NG; g++) { Donor D{{}, -1, g, true}; for (int i = W.gptr[g]; i < W.gptr[g + 1]; i++) { int r = W.gref[i]; D.refs.push_back(W.dref.size()); Code q = W.dref[r].c; W.dref.push_back({W.rp[r], q, W.Xd.data() + W.rx[r]}); } W.donor.push_back(D); } same_part(W, d, loose, false, true); make_links(W, W.ghosts, loose, true); }
    for (int g = 0; g < W.NG; g++) from.push_back(W.ghosts + g), but.push_back(-1);
    int d0 = W.dref.size(), g0 = W.donor.size(); vector<char> on(S.G.size(), 0); for (auto &c : cur) for (auto &x : c) on[x.g] = 1;       // the groups as they are drawn, only for now
    for (int g = 0; g < (int)S.G.size(); g++) if (on[g]) { Donor D{{}, -1, W.donor[S.G[g].donor].home, true}; for (u128 q = S.G[g].S; q; q &= q - 1) { DRef r = W.dref[W.donor[S.G[g].donor].refs[low(q)]]; D.refs.push_back(W.dref.size()); W.dref.push_back(r); } from.push_back(W.donor.size()); but.push_back(g); W.donor.push_back(D); } same_part(W, d0, loose, false, true); make_links(W, g0, loose, true); int n = from.size(); vector<vector<Plan>> ps(n);
#pragma omp parallel for schedule(dynamic, 16)
    for (int i = 0; i < n; i++) plan(i, ps[i]);
    vector<const Plan *> todo; for (auto &v : ps) for (auto &p : v) if (W.tried.insert(p.key).second) todo.push_back(&p); nd.resize(todo.size());
#pragma omp parallel
    { Fitter f(W);
#pragma omp for schedule(dynamic, 16)
      for (int i = 0; i < (int)todo.size(); i++) fit(f, *todo[i], nd[i]); }
    W.dref.resize(d0); W.donor.resize(g0); W.links.resize(g0); }
};

// ---------------------------------------------------------------- the result as flat lists
struct Out { vector<int> gn, gpart, gA, gt, ghome, un, ug, uh, ud, uc, left; int lost = 0; };
static Out *finish(const World &W, const Search &S) { Out *op = new Out; Out &o = *op; vector<vector<const Use *>> by(S.G.size()); for (int h = 0; h < W.NG; h++) for (auto [g, u] : S.sol[h]) by[g].push_back(&S.G[g].uses[u]); int n = 0; vector<char> cov(W.NR, 0);
  for (int g = 0; g < (int)S.G.size(); g++) { const Group &G = S.G[g]; const Donor &D = W.donor[G.donor]; vector<pair<const Use *, Map>> us; for (const Use *u : by[g]) { Map J; if (assign(W, D, G.S, u->dx, u->dy, u->R, W.tol, J)) us.push_back({u, J}); else o.lost++; } if (us.empty()) continue;
    int sh[2], k = 0; for (int a = 0; a < 2; a++) { std::map<int, int> c; c[0]; for (u128 m = G.S; m; m &= m - 1) c[-W.dref[D.refs[low(m)]].c.t[a]]++; for (auto &u : us) c[a ? u.first->dy : u.first->dx]++; int b = 0; for (auto &[v, q] : c) if (q > c[b]) b = v; sh[a] = b; }       // the shift that leaves the fewest translations to write
    for (u128 m = G.S; m; m &= m - 1, k++) { const DRef &R = W.dref[D.refs[low(m)]]; o.gpart.push_back(R.part); o.gA.insert(o.gA.end(), R.c.A, R.c.A + AX); for (int a : {0, 1}) o.gt.push_back(R.c.t[a] + sh[a]); } o.gn.push_back(k); o.ghome.push_back(D.home);
    for (auto &[u, J] : us) { o.uh.push_back(u->h); o.ug.push_back(n); o.ud.push_back(u->dx - sh[0]); o.ud.push_back(u->dy - sh[1]); int q = 0; for (auto &j : J) for (auto &v : j) o.uc.push_back(v.first), q++; o.un.push_back(q); for (int r : u->R) cov[r] = 1; } n++; }
  for (int r = 0; r < W.NR; r++) if (!cov[r]) o.left.push_back(r); return op; }

extern "C" {
void use_cost(int c) { USE = c; }
// the bytes of references without their translations, with the lists they have; two: the index of a list takes two bytes
void listed(int m, const int32_t *A, const uint32_t *list, const uint8_t *two, int32_t *out) { for (int i = 0; i < m; i++, A += AX) { int v[AX], n = 0; for (int j = 0; j < AX; j++) if (list[i] >> j & 1) v[n++] = A[j]; out[i] = n ? 4 + two[i] + packed(v, n) : 3; } }
// The glyph order as arrange() in layout.py finds it: n glyphs in the order of their characters ch, limit: the last zone where each may stand, offset: bytes in the tables of offsets.
// Every hidden glyph needs a glyph ID below 65,536, which is worth `premium` bytes.  There is one more for each composite in zone 6, and for each composite in zones 0 to 3 that keeps
// the outline that is left of it instead of giving it to a hidden glyph (own: those that may).  -> out: how many there are; the bytes of the order.  zone: where each glyph stands
void zones(int n, const int32_t *ch, const int32_t *limit, const int32_t *own, int offset, double premium, double *out, int32_t *zone) {
  const double C[7] = {offset + 6., offset + 4., offset + 3., offset + 2., 2, 0, -premium}; double cost[7] = {0}; int last = -2; vector<int8_t> from((size_t)7 * n); auto first = [&] { return std::min_element(cost, cost + 7) - cost; };
  for (int i = 0; i < n; i++) { int m = first(); double jump = cost[m] + 12 * (ch[i] - 1 == last); last = ch[i]; for (int z = 0; z < 7; z++) { bool stay = cost[z] <= jump; from[(size_t)7 * i + z] = stay ? z : m; cost[z] = z <= limit[i] ? (stay ? cost[z] : jump) + C[z] - (own[i] && z < 4 ? offset + 6 + premium : 0) : 1e9; } }
  int z = first(), k = 0; out[1] = cost[z]; for (int i = n - 1; i >= 0; i--) { zone[i] = z; k += z == 6 || (own[i] && z < 4); z = from[(size_t)7 * i + z]; } out[0] = k; out[1] += premium * k; }
void *world(int NG, int NR, int NP, double tol, int nl, const uint32_t *lists, const int32_t *rg, const int32_t *rp, const int32_t *cost, const int32_t *t, const int32_t *A, const int64_t *rx, const int32_t *pstart, const int32_t *pcptr, const int32_t *pcsig, const int32_t *pcoff, const int32_t *pclen, const int16_t *X, const double *Y,
            const int32_t *rotptr, const int32_t *rot, const int32_t *gptr, const int32_t *gref, const int32_t *lab, const int32_t *kptr, const int32_t *P, const double *c, const double *Dp, const double *Dn) {
  World *w = new World(); World &W = *w; W.NG = NG; W.NR = NR; W.NP = NP; W.tol = tol; W.lists.assign(lists, lists + nl); W.rg = rg; W.rp = rp; W.cost = cost; W.t = t; W.A = A; W.rx = rx; W.pstart = pstart; W.pcptr = pcptr; W.pcsig = pcsig; W.pcoff = pcoff; W.pclen = pclen; W.X = X; W.Y = Y; W.rotptr = rotptr; W.rot = rot; W.gptr = gptr; W.gref = gref; W.lab = lab; W.kptr = kptr; W.P = P; W.c = c; W.Dp = Dp; W.Dn = Dn;
  W.rpos.resize(NR); W.rcs.assign(1, 0); for (int g = 0; g < NG; g++) for (int i = gptr[g]; i < gptr[g + 1]; i++) W.rpos[gref[i]] = i - gptr[g]; for (int r = 0; r < NR; r++) { int n = W.nc(rp[r]); W.rcs.push_back(W.rcs[r] + n); for (int i = 0; i < n; i++) W.cref.push_back(r), W.cnum.push_back(i); }
  W.cptr.assign(1, 0); W.dptr.assign(1, 0); for (int k = 0; k < NP; k++) W.cptr.push_back(W.cptr[k] + W.row(k)), W.dptr.push_back(W.dptr[k] + (int64_t)W.K(k) * W.row(k));
  std::map<int, vector<int>> by; for (int g = 0; g < NG; g++) by[lab[g]].push_back(g); W.forms.resize(NG); for (auto &[l, v] : by) for (int g : v) for (int h : v) if (h != g) W.forms[g].push_back(h);
  for (int r = 0; r < NR; r++) { Code q; std::copy(A + (size_t)AX * r, A + (size_t)AX * r + AX, q.A); q.t[0] = t[2 * r]; q.t[1] = t[2 * r + 1]; q.bytes = W.price(q.A); W.dref.push_back({rp[r], q, Y + rx[r]}); double e = 0; for (int i = 0; i < W.row(rp[r]); i++) e = max(e, std::fabs(Y[rx[r] + i] - X[rx[r] + i])); W.miss.push_back(e > tol + EPS); } make_grid(W); make_kin(W); return w; }
// level 0: only equal codes in place; 1: also moved; 2: codes of other uses of the part; 3: also where the glyph uses other parts
int links(void *w, int level) { World &W = *(World *)w; W.dref.resize(W.NR); W.donor.clear(); W.links.clear(); W.same.clear(); W.tried.clear(); W.ghosts = -1; for (int g = 0; g < W.NG; g++) W.donor.push_back({vector<int>(W.gref + W.gptr[g], W.gref + W.gptr[g + 1]), g, g}); same_part(W, 0, W.tol, level < 2, level > 0); make_links(W, 0, W.tol, level > 2); int n = 0; for (auto &l : W.links) n += l.L.size(); return n; }
void *solve(void *w, int fixed, int worth, int swaps) { Search *S = new Search(*(World *)w, fixed, worth); S->run(1 << 30, swaps); return S; }
// new donors, with codes fitted to several outlines.  more: how many other parts to try for each code
int propose(void *w, void *s, double loose, int more) { World &W = *(World *)w; Proposer p(W, *(Search *)s, loose, more); vector<vector<NewDonor>> nd; p.run(nd); int d0 = W.dref.size(), g0 = W.donor.size(), m = install(W, nd); same_part(W, d0, W.tol, false, true); make_links(W, g0, W.tol, true); return m; }
long net(void *s) { return ((Search *)s)->net(); }
int live(void *s) { return ((Search *)s)->live(); }
int lows(void *s) { return ((Search *)s)->lows(); }
void discard(void *s) { delete (Search *)s; }
void *result(void *w, void *s, int32_t *n) { Out *o = finish(*(World *)w, *(Search *)s); n[0] = o->gn.size(); n[1] = o->gpart.size(); n[2] = o->uh.size(); n[3] = o->uc.size(); n[4] = o->left.size(); n[5] = o->lost; return o; }
void results(void *f, int32_t *gn, int32_t *ghome, int32_t *gpart, int32_t *gA, int32_t *gt, int32_t *uh, int32_t *ug, int32_t *ud, int32_t *un, int32_t *uc, int32_t *left) { Out &o = *(Out *)f; auto cp = [](const vector<int> &v, int32_t *p) { std::copy(v.begin(), v.end(), p); }; cp(o.gn, gn); cp(o.ghome, ghome); cp(o.gpart, gpart); cp(o.gA, gA); cp(o.gt, gt); cp(o.uh, uh); cp(o.ug, ug); cp(o.ud, ud); cp(o.un, un); cp(o.uc, uc); cp(o.left, left); delete &o; }
}
