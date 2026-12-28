// The shortest integer code of every use of a part.  Used by parts.py.
//
// A use y (its light and bold points minus the part's average outline) is drawn as sum_j a_j/P_j * D_j + translation, with integers a_j and one of
// two outlines D_j for each sign.  The coder looks for the fewest bytes in VARC that keep every coordinate within tol: it starts from the best real-valued
// fit with all axes, drops one atom (an axis, or one direction of the translation) after the other while a fit within tol remains, rounds, and repairs
// the rounding by moving one or two values at a time.  The result is checked in double precision.
// With a table of axis lists, the axes must be those of one list: the index of the first 128 lists takes one byte, that of the others two.
//   c++ -O3 -march=native -ffast-math -fopenmp -shared -fPIC coder.cc -o coder.so
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <new>
#include <vector>
typedef float F; static const int NM = 40, RM = 1024;
struct Mod { int n, K, R; const F *B[2][NM]; F lo[NM], hi[NM], cost[NM]; int kind[NM]; F tol; };
struct Sol { uint64_t S = 0; F a[NM] = {0}; F e = 1e9; };
struct Wk { alignas(64) F r[RM], d[RM], w[RM], wb[NM][RM], dv[2 * NM][RM], t[RM]; F M[NM][NM], L[NM][NM], I[NM][NM], g[NM], x[NM]; int id[NM], n = 0; const F *b[NM]; };
static inline const F *side(const Mod &M, int j, F a) { return M.B[a < 0][j]; }
static F resid(const Mod &M, const F *y, const Sol &s, F *__restrict r) {
  std::memcpy(r, y, M.R * sizeof(F)); for (int j = 0; j < M.n; j++) if (s.S >> j & 1 && s.a[j] != 0) { const F *__restrict b = side(M, j, s.a[j]); F a = s.a[j]; for (int i = 0; i < M.R; i++) r[i] -= a * b[i]; }
  F e = 0; for (int i = 0; i < M.R; i++) e = std::max(e, std::fabs(r[i])); return e; }
static inline F p16(const F *r, const F *d, F s, F sc, int R) { F e = 0; for (int i = 0; i < R; i++) { F v = (r[i] - s * d[i]) * sc; v *= v; v *= v; v *= v; v *= v; e += v; } return e; }
static bool chol(Wk &k, int n) { for (int i = 0; i < n; i++) for (int j = 0; j <= i; j++) { F s = k.M[i][j]; for (int q = 0; q < j; q++) s -= k.L[i][q] * k.L[j][q]; if (i == j) { if (!(s > 1e-12f)) return false; k.L[i][i] = std::sqrt(s); } else k.L[i][j] = s / k.L[j][j]; } return true; }
static void solve(Wk &k, int n) { F y[NM]; for (int i = 0; i < n; i++) { F s = k.g[i]; for (int q = 0; q < i; q++) s -= k.L[i][q] * y[q]; y[i] = s / k.L[i][i]; } for (int i = n - 1; i >= 0; i--) { F s = y[i]; for (int q = i + 1; q < n; q++) s -= k.L[q][i] * k.x[q]; k.x[i] = s / k.L[i][i]; } }
static void inverse(Wk &k) { // of the last normal matrix
  int n = k.n; F Z[NM][NM] = {{0}}; for (int c = 0; c < n; c++) for (int i = c; i < n; i++) { F t = i == c; for (int h = c; h < i; h++) t -= k.L[i][h] * Z[h][c]; Z[i][c] = t / k.L[i][i]; }
  for (int i = 0; i < n; i++) for (int j = 0; j <= i; j++) { F v = 0; for (int q = i; q < n; q++) v += Z[q][i] * Z[q][j]; k.I[i][j] = k.I[j][i] = v; } }
// lower the worst residual over the reals by weighted least squares, weights |r|^(2^pw), with a line search on the sum of 16th powers
// limit: give up as soon as the weighted least squares prove that no fit reaches it
static F relax(const Mod &M, const F *y, Sol &s, Wk &k, int its, int p0, F stop, F limit = 0) {
  F e = resid(M, y, s, k.r), best = e; int R = M.R, same = 0; Sol bs = s;
  for (int it = 0; it < its; it++) {
    int pw = std::min(p0 + it / 2, 4), n = 0; F sc = 1 / std::max(e, 1e-6f);
    if (!pw) for (int i = 0; i < R; i++) k.w[i] = 1; else { for (int i = 0; i < R; i++) { F v = k.r[i] * sc; k.w[i] = v * v; } for (int q = 1; q < pw; q++) for (int i = 0; i < R; i++) k.w[i] *= k.w[i]; for (int i = 0; i < R; i++) k.w[i] += 1e-5f; }
    for (int j = 0; j < M.n; j++) if (s.S >> j & 1) { const F *b = side(M, j, s.a[j]);
      if (s.a[j] == 0 && j < M.K) { F gp = 0, gn = 0; const F *p = M.B[0][j], *m = M.B[1][j]; for (int i = 0; i < R; i++) { F v = k.w[i] * k.r[i]; gp += v * p[i]; gn += v * m[i]; } if (gp > 0 && M.hi[j] > 0) b = p; else if (gn < 0 && M.lo[j] < 0) b = m; else continue; }
      F *__restrict o = k.wb[n]; for (int i = 0; i < R; i++) o[i] = k.w[i] * b[i]; k.b[n] = b; k.id[n++] = j; }
    k.n = n; if (!n) break; F tr = 0;
    for (int i = 0; i < n; i++) { const F *a = k.wb[i]; for (int j = 0; j <= i; j++) { F v = 0; const F *b = k.b[j]; for (int q = 0; q < R; q++) v += a[q] * b[q]; k.M[i][j] = v; } F v = 0; for (int q = 0; q < R; q++) v += a[q] * k.r[q]; k.g[i] = v; tr += k.M[i][i]; }
    for (int i = 0; i < n; i++) k.M[i][i] += 1e-5f * k.M[i][i] + 1e-7f * tr / n + 1e-12f;
    if (!chol(k, n)) { k.n = 0; break; } solve(k, n); F low = 0; if (limit > 0 && pw) { F a = 0, b = 0; for (int i = 0; i < R; i++) a += k.w[i] * k.r[i] * k.r[i], b += k.w[i]; for (int i = 0; i < n; i++) a -= k.g[i] * k.x[i]; low = a / b; } std::memset(k.d, 0, R * sizeof(F)); for (int i = 0; i < n; i++) { F x = k.x[i]; const F *b = k.b[i]; for (int q = 0; q < R; q++) k.d[q] += x * b[q]; }
    F t = 1; if (pw) { F l = 0, h = 1.2f, a = l + .382f * (h - l), b = h - .382f * (h - l), fa = p16(k.r, k.d, a, sc, R), fb = p16(k.r, k.d, b, sc, R); for (int q = 0; q < 7; q++) if (fa < fb) { h = b; b = a; fb = fa; a = l + .382f * (h - l); fa = p16(k.r, k.d, a, sc, R); } else { l = a; a = b; fa = fb; b = h - .382f * (h - l); fb = p16(k.r, k.d, b, sc, R); } t = (l + h) / 2; }
    bool flat = true; for (int i = 0; i < n; i++) { int j = k.id[i]; F o = s.a[j], v = o + t * k.x[i], v0 = v; if (j < M.K) { if (k.b[i] == M.B[0][j] ? v < 0 : v > 0) v = 0; } s.a[j] = std::min(M.hi[j], std::max(M.lo[j], v)); if (limit > 0) flat &= s.a[j] == v0; }
    F e2 = resid(M, y, s, k.r); same = e2 < best * .9995f ? 0 : same + 1; if (e2 < best) best = e2, bs = s; e = e2; if (best <= stop) break; if (limit > 0 && low > limit * limit * (flat ? 1.02f : 1.5f)) break; if (same >= 3 && pw >= 3) break; }
  s = bs; s.e = best; return best; }
static F integer(const Mod &M, const F *y, Sol &s, Wk &k, F tol) {
  int R = M.R, n = 0, id[NM]; bool ok[2 * NM]; for (int j = 0; j < M.n; j++) if (s.S >> j & 1) { s.a[j] = std::min(M.hi[j], std::max(M.lo[j], std::rint(s.a[j]))); id[n++] = j; }
  F e = resid(M, y, s, k.r), sc = 1 / tol; static const F zero[RM] = {0}; if (e <= tol) { s.e = e; return e; } F cur = p16(k.r, zero, 0, sc, R);
  for (int it = 0; it < 40; it++) { F bv = cur * .9999f; int bi = -1, bj = -1;
    for (int i = 0; i < 2 * n; i++) { int j = id[i / 2]; F st = i & 1 ? -1 : 1, o = s.a[j], v = o + st; ok[i] = v >= M.lo[j] && v <= M.hi[j]; if (!ok[i]) continue; const F *p = side(M, j, o ? o : v), *b = side(M, j, v ? v : o); F *__restrict d = k.dv[i]; for (int q = 0; q < R; q++) d[q] = v * b[q] - o * p[q]; F f = p16(k.r, d, 1, sc, R); if (f < bv) bv = f, bi = i; }
    if (bi < 0) for (int i = 0; i < 2 * n; i++) if (ok[i]) { const F *d = k.dv[i]; for (int q = 0; q < R; q++) k.t[q] = k.r[q] - d[q]; for (int j = (i | 1) + 1; j < 2 * n; j++) if (ok[j]) { F f = p16(k.t, k.dv[j], 1, sc, R); if (f < bv) bv = f, bi = i, bj = j; } }
    if (bi < 0) break; for (int b : {bi, bj}) if (b >= 0) s.a[id[b / 2]] += b & 1 ? -1 : 1; e = resid(M, y, s, k.r); cur = p16(k.r, zero, 0, sc, R); if (e <= tol) break; }
  s.e = e; return e; }
static int packed(const int *v, int n) { // bytes of the values in TupleValues form
  const int INF = 1 << 28; int z = INF, b = INF, w = INF; for (int i = 0; i < n; i++) { int m = i ? std::min(z, std::min(b, w)) : 0, nz = v[i] ? INF : std::min(z, m + 1), nb = v[i] >= -128 && v[i] <= 127 ? std::min(b + 1, m + 2) : INF, nw = std::min(w + 2, m + 3); z = nz; b = nb; w = nw; } return n ? std::min(z, std::min(b, w)) : 0; }
static F bytes(const Mod &M, const Sol &s, uint64_t list, int idx) { int v[NM], n = 0; F c = 3; for (int j = 0; j < M.K; j++) if (list >> j & 1) v[n++] = s.S >> j & 1 ? (int)s.a[j] : 0; for (int j = M.K; j < M.n; j++) if (s.S >> j & 1 && s.a[j]) c += 2; return n ? c + idx + packed(v, n) : c; }
static uint64_t used(const Mod &M, const Sol &s) { uint64_t u = 0; for (int j = 0; j < M.K; j++) if (s.S >> j & 1 && s.a[j]) u |= 1ull << j; return u; }
extern "C" void code(int m, int d, int K, const int32_t *X, const int32_t *c, const int32_t *Dp, const int32_t *Dn, const int32_t *P, double tol, int width, int nl, const uint64_t *lists, F other, int32_t *Aout, int32_t *Tout, uint64_t *Lout, F *Bout, F *Eall, F *Anext, F *Enext, uint64_t *Sio) {
  // X, c, Dp, Dn: light x y pairs, then bold; regrouped here: x first, then y, padded to 16.  width: how many atoms to try to drop at each step.
  // other: extra bytes for a list that is not in the table.  Sio: the atoms to start from (0: all), and on return those of the code.
  int h = d / 2, R = (d + 15) / 16 * 16; std::vector<F> bp((K + 2) * R), bn((K + 2) * R); auto put = [&](int i) { return i & 1 ? h + i / 2 : i / 2; }; Mod M; M.n = K + 2; M.K = K; M.R = R; M.tol = tol; const F T = tol;
  for (int j = 0; j < K; j++) { bool p = 0, n = 0; for (int i = 0; i < d; i++) { int u = Dp[j * d + i], v = Dn[j * d + i]; p |= u != 0; n |= v != 0; bp[j * R + put(i)] = (F)u / P[j]; bn[j * R + put(i)] = -(F)v / P[j]; } M.hi[j] = p ? P[j] : 0; M.lo[j] = n ? -P[j] : 0; M.kind[j] = P[j] > 127; M.cost[j] = P[j] > 127 ? 1.8f : 1; }
  for (int q : {0, 1}) { int j = K + q; for (int i = 0; i < h; i++) bp[j * R + q * h + i] = bn[j * R + q * h + i] = 1; M.lo[j] = -32000; M.hi[j] = 32000; M.kind[j] = 2; M.cost[j] = 2; }
  for (int j = 0; j < K + 2; j++) M.B[0][j] = &bp[j * R], M.B[1][j] = &bn[j * R];
  auto exact = [&](int q, const Sol &s) { const int32_t *x = X + (size_t)q * d; double e = 0; for (int i = 0; i < d; i++) { double v = c[i] - x[i]; for (int j = 0; j < K; j++) if (s.S >> j & 1 && s.a[j]) v += s.a[j] > 0 ? (double)s.a[j] / P[j] * Dp[j * d + i] : -(double)s.a[j] / P[j] * Dn[j * d + i]; int t = K + (i & 1); if (s.S >> t & 1) v += s.a[t]; e = std::max(e, std::fabs(v)); } return e <= tol + 1e-6; };
#pragma omp parallel
  { Wk *k = new (std::align_val_t(64)) Wk, *k2 = new (std::align_val_t(64)) Wk; std::vector<F> yy(R); F *y = yy.data(); std::vector<Sol> path; std::vector<std::pair<F, int>> cand;
#pragma omp for schedule(dynamic, 8)
    for (int q = 0; q < m; q++) { const int32_t *x = X + (size_t)q * d; for (int i = 0; i < d; i++) y[put(i)] = x[i] - c[i]; Sol s, done; F dc = 1e9; uint64_t dl = 0; path.clear(); if (Enext) Enext[q] = 1e9;
      uint64_t all = 0; for (int j = 0; j < M.n; j++) if (M.hi[j] > 0 || M.lo[j] < 0) all |= 1ull << j;
      if (Sio && Sio[q]) { s.S = Sio[q] & all; relax(M, y, s, *k, 12, 0, .8f * T); if (s.e > T) s = Sol(); }      // start from the atoms of an earlier code while they still fit
      if (!s.S) { s.S = all; relax(M, y, s, *k, 24, 0, .3f * T); } Eall[q] = s.e;
      if (s.e > T && Anext) { for (int j = 0; j < M.n; j++) Anext[(size_t)q * M.n + j] = s.S >> j & 1 ? s.a[j] : 0; Enext[q] = s.e; }        // no code: report the best fit with all axes
      if (s.e <= T) { path.push_back(s); Sol nx; nx.e = 1e9;
        while (true) { relax(M, y, s, *k, 1, 3, 0); if (!k->n) break; inverse(*k); std::pair<F, int> cd[NM]; int nc = 0;     // damage of leaving out one atom, by the weighted least squares
          uint64_t seen = 0; for (int i = 0; i < k->n; i++) { int j = k->id[i]; seen |= 1ull << j; F c0 = M.kind[j] == 1 && std::fabs(s.a[j]) <= 127 ? 1.f : M.cost[j]; cd[nc++] = {s.a[j] * s.a[j] / std::max(k->I[i][i], 1e-20f) / (c0 * c0), i}; }
          for (int j = 0; j < M.n; j++) if (s.S >> j & 1 && !(seen >> j & 1)) s.S &= ~(1ull << j), s.a[j] = 0;                      // atoms at zero that the fit does not want
          std::sort(cd, cd + nc); Sol bs; F bv = 1e9; nx.e = 1e9;
          for (int u = 0; u < std::min(nc, width); u++) { Sol t = s; int i = cd[u].second, j = k->id[i]; F f = s.a[j] / k->I[i][i]; for (int z = 0; z < k->n; z++) { int o = k->id[z]; F v = s.a[o] - f * k->I[z][i]; if (o < K && (s.a[o] > 0 ? v < 0 : v > 0)) v = 0; t.a[o] = std::min(M.hi[o], std::max(M.lo[o], v)); } t.S &= ~(1ull << j); t.a[j] = 0; relax(M, y, t, *k2, 7, 2, .5f * T); F c0 = M.kind[j] == 2 || (M.kind[j] == 1 && std::fabs(s.a[j]) > 127) ? 1.15f : 1.f, v = t.e / c0; if (t.e <= T) { if (v < bv) bv = v, bs = t; } else if (t.e < nx.e) nx = t; if (bv < .7f * T) break; }
          if (bv > 1e8) break; s = bs; path.push_back(s); }
        int at = -1; for (int i = (int)path.size() - 1; i >= 0 && at < 0; i--) { Sol t = path[i]; if (integer(M, y, t, *k, T) <= T * 1.0001f && exact(q, t)) done = t, at = i; }
        if (at >= 0 && Anext && nx.e < 1e8) { for (int j = 0; j < M.n; j++) Anext[(size_t)q * M.n + j] = nx.S >> j & 1 ? nx.a[j] : 0; Enext[q] = nx.e; }
        if (at < 0 && Anext) { const Sol &f = path[0]; for (int j = 0; j < M.n; j++) Anext[(size_t)q * M.n + j] = f.S >> j & 1 ? f.a[j] : 0; Enext[q] = f.e; }
        if (at >= 0) { uint64_t u = used(M, done); dl = u; dc = bytes(M, done, u, 1) + (nl ? 1e6f : 0.f);
          if (!nl) dc += other; else {
            if (u == 0) dc = bytes(M, done, 0, 1); F fb = bytes(M, done, u, 2) + other; if (u && fb < dc) dc = fb, dl = u;                  // a list of its own, if the caller allows it (other < 1e5)
            for (int i = 0; i < nl; i++) if ((lists[i] & u) == u) { F v = bytes(M, done, lists[i], i < 128 ? 1 : 2); if (v < dc) dc = v, dl = lists[i]; }
            // lists that lack an axis of this solution but are shorter than the best so far
            uint64_t mv = done.S & ~((1ull << K) - 1); int nmv = 0; for (int j = K; j < M.n; j++) nmv += (mv >> j & 1) * 2; int ks = __builtin_popcountll(u); cand.clear();
            relax(M, y, path[at], *k, 1, 3, 0); F dam[NM] = {0}; if (k->n) { inverse(*k); for (int i = 0; i < k->n; i++) dam[k->id[i]] = path[at].a[k->id[i]] * path[at].a[k->id[i]] / std::max(k->I[i][i], 1e-20f); }
            for (int i = 0; i < nl; i++) { int sz = __builtin_popcountll(lists[i]); F lb = 3 + nmv + (i < 128 ? 1 : 2) + 1 + sz; if ((lists[i] & u) == u || lb >= dc || sz < ks - 1) continue; F v = 0; for (int j = 0; j < K; j++) if (u >> j & 1 && !(lists[i] >> j & 1)) v += dam[j]; cand.push_back({lb * 1e3f + std::min(v, 900.f), i}); }
            std::sort(cand.begin(), cand.end()); int tries = 0; for (auto &cn : cand) { int i = cn.second; F lb = std::floor(cn.first / 1e3f); if (lb >= dc || tries >= 24) break; tries++; Sol t = path[at]; t.S = (lists[i] | mv) & s.S; t.S = lists[i] | mv; for (int j = 0; j < K; j++) if (!(lists[i] >> j & 1)) t.a[j] = 0; relax(M, y, t, *k2, 9, 1, .8f * T); if (t.e > T) continue; if (integer(M, y, t, *k, T) > T * 1.0001f || !exact(q, t)) continue; F v = bytes(M, t, lists[i], i < 128 ? 1 : 2); if (v < dc) dc = v, dl = lists[i], done = t; } } } }
      if (Sio) Sio[q] = dc < 1e5 ? done.S : 0;
      Bout[q] = dc; Lout[q] = dl; for (int j = 0; j < K; j++) Aout[(size_t)q * K + j] = done.S >> j & 1 && dc < 1e5 ? (int)done.a[j] : 0; for (int j : {0, 1}) Tout[2 * q + j] = done.S >> (K + j) & 1 && dc < 1e5 ? (int)done.a[K + j] : 0; }
    ::operator delete(k, std::align_val_t(64)); ::operator delete(k2, std::align_val_t(64)); } }

// The best set of disjoint pairs of strokes in every glyph: maximum-weight matching in a general graph with Edmonds' blossom algorithm, O(n^3) and exact.
// Nodes are 1 to n, blossoms the numbers after them; weights are whole numbers.
struct Blossom {
  struct E { int u, v; int64_t w; }; static constexpr int64_t INF = 1ll << 60;
  int n, nx, M, t = 0; std::vector<E> g; std::vector<int64_t> lab; std::vector<int> mate, slack, st, pa, S, vis, from; std::vector<std::vector<int>> fl; std::vector<int> q; size_t head = 0;
  Blossom(int n) : n(n), nx(n), M(n + n / 2 + 2), g(M * M), lab(M), mate(M), slack(M), st(M), pa(M), S(M), vis(M), from(M * M), fl(M) { for (int u = 0; u < M; u++) for (int v = 0; v < M; v++) G(u, v) = {u, v, 0}; }
  E &G(int u, int v) { return g[(size_t)u * M + v]; } int &from_(int b, int x) { return from[(size_t)b * M + x]; }
  int64_t gap(const E &e) { return lab[e.u] + lab[e.v] - G(e.u, e.v).w * 2; }
  void slacken(int u, int x) { if (!slack[x] || gap(G(u, x)) < gap(G(slack[x], x))) slack[x] = u; }
  void reslack(int x) { slack[x] = 0; for (int u = 1; u <= n; u++) if (G(u, x).w > 0 && st[u] != x && S[st[u]] == 0) slacken(u, x); }
  void push(int x) { if (x <= n) q.push_back(x); else for (int i : fl[x]) push(i); }
  void owner(int x, int b) { st[x] = b; if (x > n) for (int i : fl[x]) owner(i, b); }
  int place(int b, int x) { int p = std::find(fl[b].begin(), fl[b].end(), x) - fl[b].begin(); if (p % 2) { std::reverse(fl[b].begin() + 1, fl[b].end()); return (int)fl[b].size() - p; } return p; }
  void pair(int u, int v) { E e = G(u, v); mate[u] = e.v; if (u <= n) return; int x = from_(u, e.u), p = place(u, x); for (int i = 0; i < p; i++) pair(fl[u][i], fl[u][i ^ 1]); pair(x, v); std::rotate(fl[u].begin(), fl[u].begin() + p, fl[u].end()); }
  void augment(int u, int v) { for (;;) { int x = st[mate[u]]; pair(u, v); if (!x) return; pair(x, st[pa[x]]); u = st[pa[x]], v = x; } }
  int lca(int u, int v) { for (t++; u || v; std::swap(u, v)) { if (!u) continue; if (vis[u] == t) return u; vis[u] = t; u = st[mate[u]]; if (u) u = st[pa[u]]; } return 0; }
  void shrink(int u, int l, int v) {
    int b = n + 1; while (b <= nx && st[b]) b++; if (b > nx) nx++; lab[b] = 0; S[b] = 0; mate[b] = mate[l]; fl[b].assign(1, l);
    for (int x = u, y; x != l; x = st[pa[y]]) fl[b].push_back(x), fl[b].push_back(y = st[mate[x]]), push(y); std::reverse(fl[b].begin() + 1, fl[b].end());
    for (int x = v, y; x != l; x = st[pa[y]]) fl[b].push_back(x), fl[b].push_back(y = st[mate[x]]), push(y); owner(b, b);
    for (int x = 1; x <= nx; x++) G(b, x).w = G(x, b).w = 0; for (int x = 1; x <= n; x++) from_(b, x) = 0;
    for (int s : fl[b]) { for (int x = 1; x <= nx; x++) if (G(b, x).w == 0 || gap(G(s, x)) < gap(G(b, x))) G(b, x) = G(s, x), G(x, b) = G(x, s); for (int x = 1; x <= n; x++) if (from_(s, x)) from_(b, x) = s; }
    reslack(b); }
  void expand(int b) {
    for (int i : fl[b]) owner(i, i); int x = from_(b, G(b, pa[b]).u), p = place(b, x);
    for (int i = 0; i < p; i += 2) { int s = fl[b][i], y = fl[b][i + 1]; pa[s] = G(y, s).u; S[s] = 1, S[y] = 0; slack[s] = 0; reslack(y); push(y); }
    S[x] = 1, pa[x] = pa[b]; for (size_t i = p + 1; i < fl[b].size(); i++) S[fl[b][i]] = -1, reslack(fl[b][i]); st[b] = 0; }
  bool tight(const E &e) {
    int u = st[e.u], v = st[e.v]; if (S[v] == -1) { pa[v] = e.u, S[v] = 1; int y = st[mate[v]]; slack[v] = slack[y] = 0; S[y] = 0; push(y); }
    else if (S[v] == 0) { int l = lca(u, v); if (!l) { augment(u, v), augment(v, u); return true; } shrink(u, l, v); } return false; }
  bool grow() {
    std::fill(S.begin(), S.end(), -1), std::fill(slack.begin(), slack.end(), 0); q.clear(), head = 0; for (int x = 1; x <= nx; x++) if (st[x] == x && !mate[x]) pa[x] = 0, S[x] = 0, push(x); if (q.empty()) return false;
    for (;;) {
      while (head < q.size()) { int u = q[head++]; if (S[st[u]] == 1) continue; for (int v = 1; v <= n; v++) if (G(u, v).w > 0 && st[u] != st[v]) { if (gap(G(u, v)) == 0) { if (tight(E(G(u, v)))) return true; } else slacken(u, st[v]); } }
      int64_t d = INF; for (int b = n + 1; b <= nx; b++) if (st[b] == b && S[b] == 1) d = std::min(d, lab[b] / 2);
      for (int x = 1; x <= nx; x++) if (st[x] == x && slack[x]) { if (S[x] == -1) d = std::min(d, gap(G(slack[x], x))); else if (S[x] == 0) d = std::min(d, gap(G(slack[x], x)) / 2); }
      for (int u = 1; u <= n; u++) { if (S[st[u]] == 0) { if (lab[u] <= d) return false; lab[u] -= d; } else if (S[st[u]] == 1) lab[u] += d; }
      for (int b = n + 1; b <= nx; b++) if (st[b] == b) { if (S[b] == 0) lab[b] += d * 2; else if (S[b] == 1) lab[b] -= d * 2; }
      q.clear(), head = 0; for (int x = 1; x <= nx; x++) if (st[x] == x && slack[x] && st[slack[x]] != x && gap(G(slack[x], x)) == 0 && tight(E(G(slack[x], x)))) return true;
      for (int b = n + 1; b <= nx; b++) if (st[b] == b && S[b] == 1 && lab[b] == 0) expand(b); } }
  void solve() { int64_t top = 0; for (int u = 1; u <= n; u++) { st[u] = u; for (int v = 1; v <= n; v++) from_(u, v) = u == v ? u : 0, top = std::max(top, G(u, v).w); } for (int u = 1; u <= n; u++) lab[u] = top; while (grow()); } };
extern "C" void match(int ng, const int32_t *n, const int32_t *at, const int32_t *u, const int32_t *v, const F *weight, int8_t *pick) {
#pragma omp parallel for schedule(dynamic, 64)
  for (int g = 0; g < ng; g++) { int N = n[g]; std::vector<int> id(N), z; for (int i = 0; i < N; i++) id[i] = i;
    for (bool more = true; more;) { more = false; for (int e = at[g]; e < at[g + 1]; e++) if (id[u[e]] != id[v[e]]) id[u[e]] = id[v[e]] = std::min(id[u[e]], id[v[e]]), more = true; }          // strokes that edges connect
    for (int c = 0; c < N; c++) { z.assign(N, 0); int k = 0; for (int i = 0; i < N; i++) if (id[i] == c) z[i] = ++k; if (k < 2) continue; Blossom b(k);
      for (int e = at[g]; e < at[g + 1]; e++) if (id[u[e]] == c) b.G(z[u[e]], z[v[e]]).w = b.G(z[v[e]], z[u[e]]).w = std::llround(weight[e] * 1024.);
      b.solve(); for (int e = at[g]; e < at[g + 1]; e++) if (id[u[e]] == c) pick[e] = b.mate[z[u[e]]] == z[v[e]]; } } }
