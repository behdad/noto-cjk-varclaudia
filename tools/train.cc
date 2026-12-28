// The two steps that take turns while a part is trained.  Used by train.py.
//
// search() brings the codes of all uses up to date after the outlines have changed, and looks for cheaper ones.  It looks at all axis lists at once: with
// weights on the coordinates that sum to 1, the weighted least squares error of a list is a lower bound of its squared worst error, and it follows from
// Cholesky rows that lists with a common beginning share.  The most promising lists are then tried with the methods of coder.cc.  After a failed try, the
// weights move to the coordinates that were the worst, which makes the bound tighter the next time.
// refit() moves the outlines towards given codes: Newton steps for a sum of powers of the residuals, then rounding.
// Needs a processor with AVX2.
//   c++ -std=c++20 -O3 -march=native -ffast-math -fopenmp -shared -fPIC train.cc -o train.so
#include "coder.cc"
#include <bit>
#include <immintrin.h>
using std::countr_zero, std::max, std::min, std::vector; typedef uint32_t u32; typedef uint64_t u64; typedef __m256 V8; static const int AX = 16;
struct Rng { u64 s; u32 operator()() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s >> 16; } F f() { return ((*this)() & 0xffffff) / 16777216.f; } };

struct Lists { int n; const u64 *l; vector<int> size, by; // size: bytes of the index and of one value per axis; by: the lists in that order
  Lists(int n, const u64 *l) : n(n), l(l), size(n), by(n) { for (int i = 0; i < n; i++) size[i] = std::popcount(l[i]) + (i < 128 ? 2 : 3), by[i] = i; std::stable_sort(by.begin(), by.end(), [&](int a, int b) { return size[a] < size[b]; }); } };
struct Part { // the outlines regrouped as in coder.cc: x first, then y, padded to 16
  int d, h, R, K; const int32_t *c, *Dp, *Dn, *P; vector<F> bp, bn; Mod M; double tol; u64 all = 0; // all: the atoms that do something
  int put(int i) const { return i & 1 ? h + i / 2 : i / 2; }
  Part(int d, int K, const int32_t *c, const int32_t *Dp, const int32_t *Dn, const int32_t *P, double tol) : d(d), h(d / 2), R((d + 15) / 16 * 16), K(K), c(c), Dp(Dp), Dn(Dn), P(P), bp((K + 2) * R), bn((K + 2) * R), tol(tol) {
    M.n = K + 2; M.K = K; M.R = R; M.tol = tol;
    for (int j = 0; j < K; j++) { bool p = 0, n = 0; for (int i = 0; i < d; i++) { int u = Dp[j * d + i], v = Dn[j * d + i]; p |= u != 0; n |= v != 0; bp[j * R + put(i)] = (F)u / P[j]; bn[j * R + put(i)] = -(F)v / P[j]; } M.hi[j] = p ? P[j] : 0; M.lo[j] = n ? -P[j] : 0; }
    for (int q : {0, 1}) { int j = K + q; for (int i = 0; i < h; i++) bp[j * R + q * h + i] = bn[j * R + q * h + i] = 1; M.lo[j] = -32000; M.hi[j] = 32000; }
    for (int j = 0; j < K + 2; j++) { M.B[0][j] = &bp[j * R], M.B[1][j] = &bn[j * R]; if (M.hi[j] > 0 || M.lo[j] < 0) all |= 1ull << j; } }
  bool exact(const int32_t *x, const Sol &s) const { for (int i = 0; i < d; i++) { double v = c[i] - x[i]; for (int j = 0; j < K; j++) if (s.S >> j & 1 && s.a[j]) v += s.a[j] > 0 ? (double)s.a[j] / P[j] * Dp[j * d + i] : -(double)s.a[j] / P[j] * Dn[j * d + i]; int t = K + (i & 1); if (s.S >> t & 1) v += s.a[t]; if (std::fabs(v) > tol + 1e-6) return false; } return true; } };
struct Best { Sol s; F c = 1e9; u64 l = 0; };
static void price(const Mod &M, const Lists &Q, const Sol &s, Best &b) { // take s, with its best list, if that is cheaper
  u64 u = used(M, s); if (!u) { F v = bytes(M, s, 0, 1); if (v < b.c) b = {s, v, 0}; return; }
  F t = 3; for (int j = M.K; j < M.n; j++) if (s.S >> j & 1 && s.a[j]) t += 2;
  for (int i : Q.by) if (!(u & ~Q.l[i])) { if (t + Q.size[i] - 2 >= b.c) break; F v = bytes(M, s, Q.l[i], i < 128 ? 1 : 2); if (v < b.c) b = {s, v, Q.l[i]}; } }

struct Tree { // the lists, cut to the axes that the part has, as paths of axes from the lowest one; nodes in depth-first order
  vector<uint8_t> axis, depth, low, size; vector<int> end, skip; vector<u32> mask; // low: the least size of a list at or below a node; skip: the node after those below it; end: number of the list that ends here, or -1; size, mask: of each list, with the empty one first
  Tree(int K, const Lists &Q, u64 all) {
    const u32 on = all & ((1u << K) - 1); vector<uint8_t> least(1 << AX, 255); for (int i = 0; i < Q.n; i++) { u32 m = Q.l[i] & on; least[m] = min<int>(least[m], Q.size[i]); }
    vector<u32> l; for (u32 m = 1; m < 1u << AX; m++) if (least[m] < 255) l.push_back(m); auto rev = [](u32 m) { u32 r = 0; for (int j = 0; j < AX; j++) r |= (m >> j & 1) << (AX - 1 - j); return r; }; std::sort(l.begin(), l.end(), [&](u32 a, u32 b) { return rev(a) > rev(b); }); // lists that begin alike are neighbours
    vector<u32> path; mask.push_back(0); size.push_back(0);
    for (u32 m : l) { size_t k = 0; u32 at = 0; while (k < path.size() && (m & ((2u << (31 - std::countl_zero(path[k]))) - 1)) == path[k]) at = path[k++]; path.resize(k);
      for (u32 r = m & ~at; r; r &= r - 1) { at |= r & -r; axis.push_back(countr_zero(r)); depth.push_back(path.size()); path.push_back(at); bool e = least[at] < 255; end.push_back(e ? (int)mask.size() : -1); if (e) mask.push_back(at), size.push_back(least[at]); } }
    const int n = axis.size(); low.assign(n, 255); skip.assign(n, n); for (int i = n - 1; i >= 0; i--) { int v = end[i] >= 0 ? size[end[i]] : 255, j = i + 1; while (j < n && depth[j] > depth[i]) { v = min<int>(v, low[j]); j = skip[j]; } low[i] = v; skip[i] = j; } } };

// 32 uses side by side
static const int LA = 32, TOP = 32; typedef F VL __attribute__((vector_size(LA * 4))); typedef int32_t VI __attribute__((vector_size(LA * 4)));
static inline F &lane(VL &v, int l) { return ((F *)&v)[l]; }
static inline void isqrt(VL &r, const VL &x) { const V8 *p = (const V8 *)&x, h = _mm256_set1_ps(.5f), t = _mm256_set1_ps(1.5f); V8 *o = (V8 *)&r; for (int i = 0; i < LA / 8; i++) { V8 e = _mm256_rsqrt_ps(p[i]); o[i] = _mm256_mul_ps(e, _mm256_fnmadd_ps(_mm256_mul_ps(h, p[i]), _mm256_mul_ps(e, e), t)); } }
static inline void inv(VL &r, const VL &x) { const V8 *p = (const V8 *)&x, t = _mm256_set1_ps(2); V8 *o = (V8 *)&r; for (int i = 0; i < LA / 8; i++) { V8 e = _mm256_rcp_ps(p[i]); o[i] = _mm256_mul_ps(e, _mm256_fnmadd_ps(p[i], e, t)); } }
static inline void atleast(VL &x, const VL &y) { V8 *p = (V8 *)&x; const V8 *q = (const V8 *)&y; for (int i = 0; i < LA / 8; i++) p[i] = _mm256_max_ps(p[i], q[i]); }
struct Screen { VL M[AX + 2][AX + 2], b[AX + 2], yy, L[AX][AX], rd[AX], z[AX], X[AX], Y[AX], E[AX], Sx[AX], Sy[AX], Sq[AX], Zx[AX], Zy[AX], bv[TOP]; VI bi[TOP]; }; // M, b, yy: normal equations of all axes and of the translation; bv, bi: the result
static inline void least(Screen &s, int c, int id, const VL &v) { V8 *b = (V8 *)&s.bv[c]; __m256i *i = (__m256i *)&s.bi[c]; const V8 *p = (const V8 *)&v; const __m256i n = _mm256_set1_epi32(id); for (int q = 0; q < LA / 8; q++) { V8 m = _mm256_cmp_ps(p[q], b[q], _CMP_LT_OQ); b[q] = _mm256_min_ps(b[q], p[q]); i[q] = _mm256_blendv_epi8(i[q], n, _mm256_castps_si256(m)); } }
// for each use and each price below `top`: the least weighted squared error, and its list (times 4) with the directions of the translation (1: x, 2: y)
static void screen(const Tree &t, int K, Screen &s, int top) {
  const VL tiny = (VL){} + 1e-9f; int ax[AX]; for (int i = 0; i < TOP; i++) s.bv[i] = (VL){} + 1e18f, s.bi[i] = (VI){} - 1; const VL *Mx = s.M[K], *My = s.M[K + 1];
  auto ends = [&](int id, const VL &e, const VL &sx, const VL &sy, const VL &sq, const VL &zx, const VL &zy) __attribute__((always_inline)) {
    int c = 3 + t.size[id]; if (c >= top) return; least(s, c, 4 * id, e); if (c + 2 >= top) return; VL ix, iy, a = sx, b = sy; atleast(a, tiny); atleast(b, tiny); inv(ix, a); inv(iy, b); VL ex = e - zx * zx * ix, ey = e - zy * zy * iy; least(s, c + 2, 4 * id + 1, ex); least(s, c + 2, 4 * id + 2, ey);
    if (c + 4 >= top) return; VL q = sq * ix, y2 = zy - q * zx, s2 = sy - q * sq, is; atleast(s2, tiny); inv(is, s2); VL eb = ex - y2 * y2 * is; least(s, c + 4, 4 * id + 3, eb); };
  ends(0, s.yy, Mx[K], My[K + 1], My[K], s.b[K], s.b[K + 1]); const int n = t.axis.size();
  for (int i = 0; i < n; i++) { if (t.low[i] + 3 >= top) { i = t.skip[i] - 1; continue; }
    int j = t.axis[i], k = t.depth[i]; ax[k] = j; VL *__restrict l = s.L[k]; const VL *m = s.M[j]; for (int a = 0; a < k; a++) { VL e = m[ax[a]]; const VL *la = s.L[a]; for (int q = 0; q < a; q++) e -= l[q] * la[q]; l[a] = e * s.rd[a]; }
    VL d = m[j], bb = s.b[j], xx = Mx[j], yy = My[j]; for (int q = 0; q < k; q++) d -= l[q] * l[q]; for (int q = 0; q < k; q++) bb -= l[q] * s.z[q]; for (int q = 0; q < k; q++) xx -= l[q] * s.X[q]; for (int q = 0; q < k; q++) yy -= l[q] * s.Y[q];
    VL f = m[j] * 1e-4f + tiny; atleast(d, f); VL r; isqrt(r, d); s.rd[k] = r; bb *= r; xx *= r; yy *= r; s.z[k] = bb; s.X[k] = xx; s.Y[k] = yy; const bool o = k == 0;
    s.E[k] = (o ? s.yy : s.E[k - 1]) - bb * bb; s.Sx[k] = (o ? Mx[K] : s.Sx[k - 1]) - xx * xx; s.Sy[k] = (o ? My[K + 1] : s.Sy[k - 1]) - yy * yy; s.Sq[k] = (o ? My[K] : s.Sq[k - 1]) - xx * yy; s.Zx[k] = (o ? s.b[K] : s.Zx[k - 1]) - xx * bb; s.Zy[k] = (o ? s.b[K + 1] : s.Zy[k - 1]) - yy * bb;
    if (t.end[i] >= 0) ends(t.end[i], s.E[k], s.Sx[k], s.Sy[k], s.Sq[k], s.Zx[k], s.Zy[k]); } }

struct Lane { bool on = false; const int32_t *x; int q; Best b; Sol near; F e; const F *dir[AX + 2]; }; // near, e: the best real-valued fit of a cheaper code that failed, and its worst error
struct Room { alignas(128) Screen S; alignas(64) F y[LA][RM], w[LA][RM], wb[AX + 2][RM], pad[RM]; Wk k; };
// n uses X.  how[i]: 1 to bring the code up to date, 3 to look for a cheaper one as well; uses without a code always look.  per: tries for each use.
// Read and written: the codes A, T, L with their bytes B (1e5 or more: none), the near misses An (n x (K + 2)) with their errors En, and the weights of the coordinates Wt (n x d).
extern "C" void search(int n, int d, int K, const int32_t *X, const int32_t *c, const int32_t *Dp, const int32_t *Dn, const int32_t *P, double tol_, int nl, const u64 *lists, int per, u64 seed, const uint8_t *how, int32_t *A, int32_t *T, int64_t *L, F *B, F *An, F *En, F *Wt) {
  const F MID = .75f, SLOPE = 8, MIX = .3f, FLIP = .3f; // a bound of MID units means an even chance, and the chance falls with SLOPE; MIX: part of equal weights; FLIP: how often an axis that is not in use turns to its other direction
  Part p(d, K, c, Dp, Dn, P, tol_); Lists Q(nl, lists); const Mod &M = p.M; Tree t(K, Q, p.all); Rng g{seed * 0x9e3779b97f4a7c15ull + 1}; for (int i = 0; i < 8; i++) g(); const int R = M.R, mk = K + 2; const F tol = tol_, base = 1.f / d;
  Room *U = new (std::align_val_t(128)) Room; Screen *S = &U->S; Wk &k = U->k; auto &y = U->y; auto &w = U->w; F *pad = U->pad; std::memset(pad, 0, sizeof U->pad); for (int i = 0; i < d; i++) pad[p.put(i)] = 1; vector<Lane> a(LA); vector<int> ord;
  auto outline = [&](int q, F *yy) { const int32_t *x = X + (size_t)q * d; std::memset(yy, 0, R * sizeof(F)); for (int i = 0; i < d; i++) yy[p.put(i)] = x[i] - c[i]; return x; };
  auto sol = [&](int q) { Sol s; for (int j = 0; j < K; j++) if (int v = A[(size_t)q * K + j]) s.S |= 1ull << j, s.a[j] = v; for (int j : {0, 1}) if (int v = T[2 * q + j]) s.S |= 1ull << (K + j), s.a[K + j] = v; return s; };
  auto missed = [&](int q) { Sol s; for (int j = 0; j < mk; j++) if (F v = An[(size_t)q * mk + j]) s.S |= 1ull << j, s.a[j] = v; return s; };
  auto store = [&](const Lane &z) { int q = z.q; const Sol &s = z.b.s; bool ok = z.b.c < 1e5f; B[q] = z.b.c; L[q] = ok ? z.b.l : 0; for (int j = 0; j < K; j++) A[(size_t)q * K + j] = ok && s.S >> j & 1 ? (int)s.a[j] : 0; for (int j : {0, 1}) T[2 * q + j] = ok && s.S >> (K + j) & 1 ? (int)s.a[K + j] : 0;
    En[q] = z.e; for (int j = 0; j < mk; j++) An[(size_t)q * mk + j] = z.e < 1e8f && z.near.S >> j & 1 ? z.near.a[j] : 0; };
  auto whole = [&](Lane &z, const F *yy, Sol s) { Sol f = s; if (s.e <= tol) { if (integer(M, yy, s, k, tol) <= tol * 1.0001f && p.exact(z.x, s)) { price(M, Q, s, z.b); return true; } f = s; } if (f.e < z.e) z.near = f, z.e = max(f.e, tol * 1.0001f); return false; }; // round a fit; if that fails, it is a near miss
  for (int q = 0; q < n; q++) { Lane z; F *yy = y[0]; z.q = q; z.x = outline(q, yy); z.e = 1e9; // the codes as they are, or their axes with new values
    if (B[q] < 1e5f) { Sol s = sol(q); s.S &= p.all; F e = resid(M, yy, s, k.r); if (e <= tol * 1.0001f && p.exact(z.x, s)) z.b = {s, B[q], (u64)L[q]}; else { s.S |= L[q] & p.all & ((1u << K) - 1); relax(M, yy, s, k, 9, 1, .8f * tol); whole(z, yy, s); } }
    else if (En[q] < 1e8f) { Sol s = missed(q); s.S &= p.all; relax(M, yy, s, k, 9, 1, .8f * tol); whole(z, yy, s); }
    store(z); if (B[q] >= 1e5f || how[q] & 2) ord.push_back(q); }
  std::sort(ord.begin(), ord.end(), [&](int i, int j) { return B[i] != B[j] ? B[i] > B[j] : i < j; }); // uses of about the same price share a screen
  for (size_t q0 = 0; q0 < ord.size(); q0 += LA) { const int m = min<int>(LA, ord.size() - q0); F hi = 0;
    for (int l = 0; l < LA; l++) { Lane &z = a[l]; z.on = l < m; if (!z.on) { lane(S->yy, l) = 0; for (int j = 0; j < mk; j++) { lane(S->b[j], l) = 0; for (int i = 0; i < mk; i++) lane(S->M[j][i], l) = j == i; } continue; }
      const int q = ord[q0 + l]; F *yy = y[l], *ww = w[l]; z.q = q; z.x = outline(q, yy); z.b = Best(); z.near = missed(q); z.e = En[q]; if (B[q] < 1e5f) z.b = {sol(q), B[q], (u64)L[q]}; std::memset(ww, 0, R * sizeof(F)); for (int i = 0; i < d; i++) ww[p.put(i)] = MIX * base + (1 - MIX) * Wt[(size_t)q * d + i]; hi = max(hi, z.b.c < 1e5f ? z.b.c : TOP - 1.f);
      for (int j = 0; j < K; j++) { const F *u = M.B[0][j], *v = M.B[1][j]; bool neg = M.lo[j] != 0; // which direction of each axis
        if (neg && M.hi[j] != 0) { if (z.b.c < 1e5f && z.b.s.S >> j & 1 && z.b.s.a[j]) neg = z.b.s.a[j] < 0; else { F cu = 0, cv = 0; for (int i = 0; i < R; i++) cu += ww[i] * u[i] * yy[i]; for (int i = 0; i < R; i++) cv -= ww[i] * v[i] * yy[i]; neg = cv > cu; if (g.f() < FLIP) neg = !neg; } } z.dir[j] = neg ? v : u; }
      z.dir[K] = M.B[0][K]; z.dir[K + 1] = M.B[0][K + 1]; F e = 0; for (int i = 0; i < R; i++) e += ww[i] * yy[i] * yy[i]; lane(S->yy, l) = e;
      for (int j = 0; j < mk; j++) { const F *u = z.dir[j]; F *__restrict o = U->wb[j]; for (int i = 0; i < R; i++) o[i] = ww[i] * u[i]; F s = 0; for (int i = 0; i < R; i++) s += o[i] * yy[i]; lane(S->b[j], l) = s; for (int r = 0; r <= j; r++) { const F *v = z.dir[r]; F s = 0; for (int i = 0; i < R; i++) s += o[i] * v[i]; lane(S->M[j][r], l) = lane(S->M[r][j], l) = s; } } }
    screen(t, K, *S, (int)std::ceil(hi));
    for (int l = 0; l < m; l++) { Lane &z = a[l]; const F *yy = y[l]; F top = z.b.c < 1e5f ? z.b.c - .5f : TOP - 1.f; bool failed = false;
      for (int u = 0; u < per; u++) { F best = 0; int at = -1; // the price with the most bytes to expect
        for (int c = 3; c < TOP && c < top; c++) { F v = lane(S->bv[c], l); if (v > 1e17f) continue; F gain = min(top + .5f - c, 4.f) / (1 + std::exp((std::sqrt(max(v, 0.f)) - MID) * SLOPE)); if (gain > best) best = gain, at = c; }
        if (z.b.c >= 1e5f && best < .05f) { F lo = 1e17f; at = -1; for (int c = 3; c < TOP; c++) { F v = lane(S->bv[c], l); if (v < lo) lo = v, at = c; } best = 1; } if (at < 0 || best < 4e-3f) break;
        const int id = ((int *)&S->bi[at])[l]; lane(S->bv[at], l) = 1e18f; Sol s; s.S = t.mask[id / 4] | (u64)(id % 4) << K; int nk = 0; for (u64 r = s.S; r; r &= r - 1) k.id[nk++] = countr_zero(r); if (!nk) continue; // least squares with these weights, and from there to the least worst error
        for (int i = 0; i < nk; i++) { for (int j = 0; j <= i; j++) k.M[i][j] = lane(S->M[k.id[i]][k.id[j]], l); k.g[i] = lane(S->b[k.id[i]], l); k.M[i][i] *= 1.0001f; k.M[i][i] += 1e-9f; }
        if (chol(k, nk)) { solve(k, nk); for (int i = 0; i < nk; i++) { int j = k.id[i]; F v = k.x[i]; if (j < K) v = z.dir[j] == M.B[1][j] ? min(v, 0.f) : max(v, 0.f); s.a[j] = min(M.hi[j], max(M.lo[j], v)); } }
        relax(M, yy, s, k, 9, 1, .8f * tol, tol); bool out = s.e > tol; F was = z.b.c; if (whole(z, yy, s) && z.b.c < was) z.e = 1e9, top = z.b.c - .5f;
        if (out && !failed) { failed = true; F e = resid(M, yy, s, k.r), sum = 0; for (int i = 0; i < R; i++) { F v = k.r[i] / e; v *= v; v *= v; v *= v; k.t[i] = v * v * pad[i]; sum += k.t[i]; } for (int i = 0; i < d; i++) Wt[(size_t)z.q * d + i] = MIX * base + (1 - MIX) * k.t[p.put(i)] / sum; } }
      store(z); } }
  ::operator delete(U, std::align_val_t(128)); }

// Outlines for given codes: D (N x d; the average, then the directions) moves by Newton steps for the sum of w (|r| / tol)^p, all coordinates side by side; then the numbers are rounded one row after the other, each with
// regard to those before, and move by one while that helps.  Beyond CAP * tol the loss is linear.  Y (m x d): the outlines without their translations; the atoms id with values z in at[i] .. at[i + 1] draw them.
// rep[c], off[c]: coordinate c keeps the distance off[c] from coordinate rep[c].  kind[j]: 1 if row j is the same for light and bold, 2 if it does nothing in light.
template <int p> static void refit_(int m, int d, int N, const F *Y0, const F *w, const int32_t *at, const int32_t *id0, const F *z, int32_t *D0, F tol, int its, int sweeps, const int32_t *rep, const int32_t *off, const uint8_t *kind) {
  const F CAP = 1.3f, RIDGE = 1e-3f, it_ = 1 / tol; const int V = (d + 7) / 8 * 8, h = d / 2; vector<F *> all; auto mem = [&](size_t n) { F *q = (F *)std::aligned_alloc(64, (n * sizeof(F) + 63) / 64 * 64); std::memset(q, 0, n * sizeof(F)); all.push_back(q); return q; };
  F *Y = mem((size_t)m * V), *r = mem((size_t)m * V), *D = mem((size_t)N * V), *O = mem((size_t)N * V), *M = mem((size_t)N * (N + 1) / 2 * V), *b = mem((size_t)N * V);
  vector<int> row, pos(N), id(at[m]); for (int one : {0, 1}) for (int j = 0; j < N; j++) if ((kind[j] == 1) == one) pos[j] = row.size(), row.push_back(j); const int Nf = std::count_if(kind, kind + N, [](int k) { return k != 1; }); for (int a = 0; a < at[m]; a++) id[a] = pos[id0[a]]; // the rows that are the same for light and bold come last
  vector<std::pair<int, int>> tied; for (int c = 0; c < d; c++) if (rep[c] != c) tied.push_back({c, rep[c]}); auto still = [&](int j) { return j < Nf && kind[row[j]] == 2 ? h : 0; }; // how many coordinates of a row stay at zero
  auto fold = [&](F *v) { for (auto &[c, r] : tied) v[r] += v[c]; }; auto unfold = [&](F *v) { for (auto &[c, r] : tied) v[c] = v[r]; }; auto both = [&](F *v) { for (int c = 0; c < h; c++) v[c] = v[c + h] = v[c] + v[c + h]; };
  auto tri = [&](int i, int j) { return i >= j ? M + (size_t)(i * (i + 1) / 2 + j) * V : M + (size_t)(j * (j + 1) / 2 + i) * V; }; for (int j = 0; j < N; j++) for (int c = 0; c < d; c++) O[j * V + c] = D0[row[j] * d + c] - (j == 0 ? off[c] : 0); std::memcpy(D, O, (size_t)N * V * sizeof(F));
  for (int i = 0; i < m; i++) for (int c = 0; c < d; c++) Y[(size_t)i * V + c] = Y0[(size_t)i * d + c] - off[c];
  auto pw2 = [](F s) __attribute__((always_inline)) { F q = 1; for (int i = 4; i <= p; i += 2) q *= s; return q; }; // s = a^2 -> a^(p - 2)
  auto loss = [=](F x) __attribute__((always_inline)) { F b = std::fabs(x) * it_, a = min(b, CAP), s = a * a; return pw2(s) * (s + p * a * (b - a)); };
  auto residuals = [&](const F *D, F *r) { for (int i = 0; i < m; i++) { F *__restrict q = r + (size_t)i * V; std::memcpy(q, Y + (size_t)i * V, V * sizeof(F)); for (int a = at[i]; a < at[i + 1]; a++) { const F *__restrict e = D + (size_t)id[a] * V; F s = z[a]; for (int c = 0; c < V; c++) q[c] -= s * e[c]; } } };
  alignas(64) F g[RM], hs[RM], dl[RM], tr[RM], now[RM], s1[RM], s2[RM], s3[RM], st[RM]; residuals(D, r);
  for (int it = 0; it < its; it++) {
    std::memset(M, 0, (size_t)N * (N + 1) / 2 * V * sizeof(F)); std::memset(b, 0, (size_t)N * V * sizeof(F)); std::memset(tr, 0, sizeof tr); std::memset(now, 0, sizeof now); // gradient and second derivatives
    for (int i = 0; i < m; i++) { const F *__restrict q = r + (size_t)i * V; F wi = w[i]; for (int c = 0; c < V; c++) { F x = q[c] * it_, v = std::fabs(x), a = min(v, CAP), s = a * a, e = pw2(s), gg = p * e * a, hh = v > CAP ? p * e : p * (p - 1) * e; g[c] = wi * it_ * std::copysign(gg, x); hs[c] = wi * it_ * it_ * (hh + 1e-3f); tr[c] += hs[c]; now[c] += wi * e * (s + p * a * (v - a)); }
      for (int u = at[i]; u < at[i + 1]; u++) { F zu = z[u]; int iu = id[u]; F *__restrict bb = b + (size_t)iu * V; for (int c = 0; c < V; c++) bb[c] += zu * g[c]; for (int k = at[i]; k <= u; k++) { F s = zu * z[k]; F *__restrict t = tri(iu, id[k]); for (int c = 0; c < V; c++) t[c] += s * hs[c]; } } }
    if (tied.size()) { for (int j = 0; j < N * (N + 1) / 2; j++) fold(M + (size_t)j * V); for (int j = 0; j < N; j++) fold(b + (size_t)j * V); fold(tr); fold(now); }
    for (int j = 0; j < N; j++) { F *t = tri(j, j); for (int c = 0; c < V; c++) t[c] = t[c] * (1 + 1e-4f) + RIDGE * tr[c] / m + 1e-6f; for (int c = 0; c < still(j); c++) t[c] = 1e30f, b[(size_t)j * V + c] = 0; }
    for (int i = 0; i < N; i++) { F *__restrict bi = b + (size_t)i * V; // Cholesky; the diagonal holds reciprocals
      for (int j = 0; j <= i; j++) { F *__restrict t = tri(i, j); auto minus = [&](int k) { const F *__restrict e = tri(i, k), *__restrict f = tri(j, k); for (int c = 0; c < V; c++) t[c] -= e[c] * f[c]; }; for (int k = 0; k < min(j, Nf); k++) minus(k); if (j >= Nf) { both(t); for (int k = Nf; k < j; k++) minus(k); }
        if (i == j) for (int c = 0; c < V; c++) t[c] = 1 / std::sqrt(max(t[c], 1e-9f)); else { const F *__restrict e = tri(j, j); for (int c = 0; c < V; c++) t[c] *= e[c]; } }
      auto minus = [&](int k) { const F *__restrict e = tri(i, k), *__restrict f = b + (size_t)k * V; for (int c = 0; c < V; c++) bi[c] -= e[c] * f[c]; }; for (int k = 0; k < min(i, Nf); k++) minus(k); if (i >= Nf) { both(bi); for (int k = Nf; k < i; k++) minus(k); } const F *__restrict e = tri(i, i); for (int c = 0; c < V; c++) bi[c] *= e[c]; }
    for (int i = N - 1; i >= 0; i--) { F *__restrict bi = b + (size_t)i * V; for (int k = i + 1; k < N; k++) { const F *__restrict e = tri(k, i), *__restrict f = b + (size_t)k * V; for (int c = 0; c < V; c++) bi[c] -= e[c] * f[c]; } const F *__restrict e = tri(i, i); for (int c = 0; c < V; c++) bi[c] *= e[c]; }
    for (int j = 0; j < N; j++) unfold(b + (size_t)j * V); std::memset(s1, 0, sizeof s1); std::memset(s2, 0, sizeof s2); std::memset(s3, 0, sizeof s3); // three lengths of the step at once
    for (int i = 0; i < m; i++) { const F *__restrict q = r + (size_t)i * V; std::memset(dl, 0, V * sizeof(F)); for (int a = at[i]; a < at[i + 1]; a++) { const F *__restrict e = b + (size_t)id[a] * V; F s = z[a]; for (int c = 0; c < V; c++) dl[c] += s * e[c]; } F wi = w[i]; for (int c = 0; c < V; c++) s1[c] += wi * loss(q[c] - dl[c]); for (int c = 0; c < V; c++) s2[c] += wi * loss(q[c] - .5f * dl[c]); for (int c = 0; c < V; c++) s3[c] += wi * loss(q[c] - .2f * dl[c]); }
    for (F *v : {s1, s2, s3}) fold(v); if (Nf < N) for (F *v : {s1, s2, s3, now}) both(v);
    F gain = 0, tot = 0; for (int c = 0; c < V; c++) { F v = now[c], s = 0; if (s1[c] < v) v = s1[c], s = 1; if (s2[c] < v) v = s2[c], s = .5f; if (s3[c] < v) v = s3[c], s = .2f; st[c] = s; if (c < d && rep[c] == c) gain += now[c] - v, tot += now[c]; } unfold(st);
    for (int j = 0; j < N; j++) { F *__restrict e = D + (size_t)j * V; const F *__restrict q = b + (size_t)j * V; for (int c = 0; c < V; c++) e[c] += st[c] * q[c]; }
    for (int i = 0; i < m; i++) { F *__restrict q = r + (size_t)i * V; for (int a = at[i]; a < at[i + 1]; a++) { const F *__restrict e = b + (size_t)id[a] * V; F s = z[a]; for (int c = 0; c < V; c++) q[c] -= s * st[c] * e[c]; } }
    if (gain < 1e-3f * tot) break; }
  vector<int> n0(N + 1), ci(at[m]); vector<F> cz(at[m]); for (int a = 0; a < at[m]; a++) n0[id[a] + 1]++; for (int j = 0; j < N; j++) n0[j + 1] += n0[j]; { vector<int> q(n0.begin(), n0.end() - 1); for (int i = 0; i < m; i++) for (int a = at[i]; a < at[i + 1]; a++) ci[q[id[a]]] = i, cz[q[id[a]]++] = z[a]; } // the uses of each row
  auto sweep = [&](F *D, F *r) { for (int s = 0; s < sweeps; s++) { int moved = 0; for (int j = 0; j < N; j++) { if (n0[j] == n0[j + 1]) continue; std::memset(s1, 0, sizeof s1); std::memset(s2, 0, sizeof s2);
      for (int a = n0[j]; a < n0[j + 1]; a++) { const F *__restrict q = r + (size_t)ci[a] * V; F zz = cz[a], wi = w[ci[a]]; for (int c = 0; c < V; c++) { F o = loss(q[c]); s1[c] += wi * (loss(q[c] - zz) - o); s2[c] += wi * (loss(q[c] + zz) - o); } }
      fold(s1), fold(s2); if (j >= Nf) both(s1), both(s2); int mv = 0; for (int c = 0; c < V; c++) { st[c] = c < still(j) ? 0.f : s1[c] < min(s2[c], -1e-5f) ? 1.f : s2[c] < -1e-5f ? -1.f : 0.f; mv += st[c] != 0; } if (!mv) continue; unfold(st); moved += mv; F *__restrict e = D + (size_t)j * V; for (int c = 0; c < V; c++) e[c] += st[c];
      for (int a = n0[j]; a < n0[j + 1]; a++) { F *__restrict q = r + (size_t)ci[a] * V; F zz = cz[a]; for (int c = 0; c < V; c++) q[c] -= zz * st[c]; } } if (!moved) break; } };
  auto each = [&](const F *r, F *out) { std::memset(out, 0, V * sizeof(F)); for (int i = 0; i < m; i++) { const F *__restrict q = r + (size_t)i * V; F wi = w[i]; for (int c = 0; c < V; c++) out[c] += wi * loss(q[c]); } };
  F *x = mem((size_t)N * V), *dx = mem((size_t)N * V), *r1 = mem((size_t)m * V);
  for (int i = N - 1; i >= 0; i--) { F *__restrict xi = x + (size_t)i * V, *__restrict di = dx + (size_t)i * V; const F *__restrict Di = D + (size_t)i * V, *__restrict ri = tri(i, i); std::memset(dl, 0, sizeof dl); for (int j = i + 1; j < N; j++) { const F *__restrict e = tri(j, i), *__restrict f = dx + (size_t)j * V; for (int c = 0; c < V; c++) dl[c] += e[c] * f[c]; }
    for (int c = 0; c < V; c++) xi[c] = min(16000.f, max(-16000.f, std::rint(Di[c] - dl[c] * ri[c]))); for (int c = 0; c < still(i); c++) xi[c] = 0; unfold(xi); for (int c = 0; c < V; c++) di[c] = xi[c] - Di[c]; if (n0[i] == n0[i + 1]) for (int c = 0; c < V; c++) xi[c] = O[(size_t)i * V + c], di[c] = 0; } // rows without a use stay as they are
  residuals(x, r); sweep(x, r); residuals(O, r1); sweep(O, r1); each(r, g); each(r1, hs); for (F *v : {g, hs}) { fold(v); if (Nf < N) both(v); } for (int c = 0; c < V; c++) st[c] = hs[c] <= g[c]; unfold(st); // the old numbers with the same moves; each coordinate takes the better ones
  for (int j = 0; j < N; j++) for (int c = 0; c < d; c++) D0[row[j] * d + c] = (int)(st[c] ? O : x)[(size_t)j * V + c] + (j == 0 ? off[c] : 0); for (F *q : all) std::free(q); }
extern "C" void refit(int m, int d, int N, const F *Y, const F *w, const int32_t *at, const int32_t *id, const F *z, int32_t *D, F tol, int p, int its, int sweeps, const int32_t *rep, const int32_t *off, const uint8_t *kind) {
  (p <= 2 ? refit_<2> : p <= 4 ? refit_<4> : p <= 6 ? refit_<6> : p <= 8 ? refit_<8> : refit_<12>)(m, d, N, Y, w, at, id, z, D, tol, its, sweeps, rep, off, kind); }
