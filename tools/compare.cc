// Compare all outlines of two fonts through HarfBuzz.  usage: compare A.otf B.otf all|MAP wght...
// Set FUNCS to ft or fontations to read B through FreeType or skrifa; A is always read by HarfBuzz itself.  With the same
// font as A and B, this checks that the renderers agree.  Those two leave out lines of no length, so these are then ignored,
// and FreeType doesn't read VORG, so vertical origins are not compared.  LIMIT sets the allowed distance, 2.02 by default.
// Contours of TrueType fonts run the other way.
// If only B is TrueType, its quadratic curves stand for cubic ones, so distances are measured along the curves.
// MAP: file of native uint32s, the glyph ID in B of every glyph in A.
// Contours are matched regardless of order and start point; reports the largest point distance per axis.
#include <hb.h>
#include <hb-ot.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <functional>
#include <string>
#include <thread>
#include <vector>
static const int S = 64; // FreeType rounds to 1/64 of the scale
struct P { float x, y; }; struct C { std::string s; std::vector<P> p; bool shut = false; }; typedef std::vector<C> O;
static void mv(hb_draw_funcs_t*, void*d, hb_draw_state_t*, float x, float y, void*) { ((O*)d)->push_back({"", {{x, y}}}); }
static void ln(hb_draw_funcs_t*, void*d, hb_draw_state_t*, float x, float y, void*) { auto &c = ((O*)d)->back(); c.s += 'l'; c.p.push_back({x, y}); }
static void cu(hb_draw_funcs_t*, void*d, hb_draw_state_t*, float a, float b, float e, float f, float x, float y, void*) { auto &c = ((O*)d)->back(); c.s += 'c'; c.p.push_back({a, b}); c.p.push_back({e, f}); c.p.push_back({x, y}); }
static bool strict = true, curves = false; static float lim = 2.02;
static O get(hb_font_t *f, hb_draw_funcs_t *df, unsigned g, bool tt) {
  O o; hb_font_draw_glyph(f, g, df, &o); O r; for (auto &c : o) for (auto &p : c.p) p.x /= S, p.y /= S;
  for (auto &c : o) { while (c.p.size() > 1 && !c.s.empty()) { P a = c.p[0], b = c.p.back(); if (fabs(a.x - b.x) < .01 && fabs(a.y - b.y) < .01) { c.p.pop_back(); c.shut = true; break; } c.s += 'l'; break; }
    if (tt) { std::reverse(c.s.begin(), c.s.end()); if (c.p.size()) std::reverse(c.p.begin() + 1, c.p.end()); }
    if (c.s.size()) r.push_back(c); }
  return r; }
static O tidy(O o, float eps) { // without lines shorter than eps
  for (auto &c : o) { size_t i = 0; for (size_t k = 0; k < c.s.size();) { size_t n = c.p.size(), e = (i + 1) % n; if (c.s[k] == 'l' && n > 1 && fabs(c.p[i].x - c.p[e].x) < eps && fabs(c.p[i].y - c.p[e].y) < eps) { c.p.erase(c.p.begin() + (e ? e : i)); c.s.erase(k, 1); } else { i += c.s[k] == 'l' ? 1 : 3; k++; } } }
  O r; for (auto &c : o) if (c.s.size()) r.push_back(c); return r; }
static float along(const C &a, const C &b, size_t off) { // distance of the curves instead of their control points
  size_t n = a.p.size(), i = 0; float m = 0; auto d = [&](size_t k) { P p = a.p[k % n], q = b.p[(k + off) % n]; return P{p.x - q.x, p.y - q.y}; };
  for (char c : a.s) { P e[4] = {d(i)}; m = std::max(m, std::max(std::fabs(e[0].x), std::fabs(e[0].y))); if (c == 'l') { i++; continue; } for (int k = 1; k < 4; k++) e[k] = d(i + k); i += 3;
    for (float t = 1 / 32.f; t < 1; t += 1 / 32.f) { float u = 1 - t, w[4] = {u * u * u, 3 * t * u * u, 3 * t * t * u, t * t * t}, x = 0, y = 0; for (int k = 0; k < 4; k++) x += w[k] * e[k].x, y += w[k] * e[k].y; m = std::max(m, std::max(std::fabs(x), std::fabs(y))); } }
  return m; }
static float dist(const C &a, const C &b) { // best over start points
  // a closing edge can shrink to nothing at one weight; then put it back before comparing
  if (a.s.size() + 1 == b.s.size() && a.shut) { C x = a; x.s += 'l'; x.p.push_back(x.p[0]); x.shut = false; return dist(x, b); }
  if (b.s.size() + 1 == a.s.size() && b.shut) { C x = b; x.s += 'l'; x.p.push_back(x.p[0]); x.shut = false; return dist(a, x); }
  size_t n = a.p.size(); if (n != b.p.size() || a.s.size() != b.s.size()) return 1e9; float best = 1e9; size_t off = 0;
  for (size_t r = 0; r < b.s.size(); r++) { if (b.s.substr(r) + b.s.substr(0, r) == a.s) { float m = 0; for (size_t i = 0; i < n && (curves || m < best); i++) { P q = b.p[(i + off) % n]; m = std::max(m, std::max(std::fabs(a.p[i].x - q.x), std::fabs(a.p[i].y - q.y))); }
      if (curves) m = along(a, b, off); best = std::min(best, m); } off += b.s[r] == 'l' ? 1 : 3; }
  return best; }
static float differ(const O &a, const O &b) {
  if (a.size() != b.size()) return 1e9; size_t n = a.size(); float m = 0; std::vector<char> used(n);
  for (auto &x : a) { float best = 1e9; int k = -1; for (size_t j = 0; j < b.size(); j++) if (!used[j]) { float d = dist(x, b[j]); if (d < best) best = d, k = j; } if (k >= 0) used[k] = 1; m = std::max(m, best); }
  if (m <= lim) return m;
  // contours that nearly coincide can take each other's partner; then look for any one-to-one match within the limit
  std::vector<int> at(n, -1); std::function<bool(size_t)> find = [&](size_t i) { for (size_t j = 0; j < n; j++) if (!used[j] && dist(a[i], b[j]) <= lim) { used[j] = 1; if (at[j] < 0 || find(at[j])) { at[j] = i; return true; } } return false; };
  for (size_t i = 0; i < n; i++) { std::fill(used.begin(), used.end(), 0); if (!find(i)) return m; }
  m = 0; for (size_t j = 0; j < n; j++) m = std::max(m, dist(a[at[j]], b[j])); return m; }
int main(int c, char **v) {
  unsigned ng = 0, nt = 16; bool every = std::string(v[3]) == "all"; std::vector<uint32_t> map; if (FILE *mf = every ? nullptr : fopen(v[3], "rb")) { uint32_t x; while (fread(&x, 4, 1, mf) == 1) map.push_back(x); fclose(mf); }
  hb_face_t *fa[2]; for (int i = 0; i < 2; i++) { hb_blob_t *b = hb_blob_create_from_file_or_fail(v[1 + i]); if (!b) return 2; fa[i] = hb_face_create(b, 0); }
  if (every) for (unsigned g = 0; g < hb_face_get_glyph_count(fa[0]); g++) map.push_back(g);
  ng = map.size(); if (!ng) return 2;
  printf("harfbuzz %s; glyphs %u vs %u\n", hb_version_string(), hb_face_get_glyph_count(fa[0]), hb_face_get_glyph_count(fa[1])); bool fail = false;
  bool tt[2]; for (int i = 0; i < 2; i++) { hb_blob_t *b = hb_face_reference_table(fa[i], HB_TAG('G','L','Y','F')), *q = hb_face_reference_table(fa[i], HB_TAG('g','l','y','f')); tt[i] = hb_blob_get_length(b) || hb_blob_get_length(q); hb_blob_destroy(b); hb_blob_destroy(q); }
  curves = tt[1] && !tt[0]; const char *fn = getenv("FUNCS"), *ls = getenv("LIMIT"); if (ls) lim = atof(ls); strict = !fn || std::string(fn) == "ot"; bool vo = !fn || std::string(fn) != "ft"; std::vector<hb_font_t *> F; // made here: FreeType can't open faces in several threads
  for (unsigned t = 0; t < nt; t++) for (int i = 0; i < 2; i++) { hb_font_t *f = hb_font_create(fa[i]); int u = hb_face_get_upem(fa[i]) * S; hb_font_set_scale(f, u, u); if (!hb_font_set_funcs_using(f, i && fn ? fn : "ot")) { fprintf(stderr, "no font functions %s\n", fn); return 2; } F.push_back(f); }
  for (int w = 4; w < c; w++) { std::vector<float> e(ng); std::vector<int> adv(ng); std::vector<std::thread> T;
    for (unsigned t = 0; t < nt; t++) T.emplace_back([&, t] { hb_draw_funcs_t *df = hb_draw_funcs_create(); hb_draw_funcs_set_move_to_func(df, mv, 0, 0); hb_draw_funcs_set_line_to_func(df, ln, 0, 0); hb_draw_funcs_set_cubic_to_func(df, cu, 0, 0);
      hb_font_t *f[2]; hb_variation_t va = {HB_TAG('w','g','h','t'), (float)atof(v[w])}; for (int i = 0; i < 2; i++) { f[i] = F[2 * t + i]; hb_font_set_variations(f[i], &va, 1); }
      for (unsigned g = t; g < ng; g += nt) { O a = get(f[0], df, g, tt[0]); O b = get(f[1], df, map[g], tt[1]); unsigned h = map[g]; hb_position_t q[4]; hb_font_get_glyph_v_origin(f[0], g, q, q + 1); hb_font_get_glyph_v_origin(f[1], h, q + 2, q + 3);
        adv[g] = hb_font_get_glyph_h_advance(f[0], g) != hb_font_get_glyph_h_advance(f[1], h) || hb_font_get_glyph_v_advance(f[0], g) != hb_font_get_glyph_v_advance(f[1], h) || (vo && (q[0] != q[2] || q[1] != q[3]));
        // rounding can bring a short line just above or below any limit, so try several
        e[g] = 1e9; for (float eps : {0.f, .01f, .02f, .03f, .04f, .07f, 1.01f}) { if (eps && (strict || e[g] <= lim) || eps > lim) break; e[g] = std::min(e[g], differ(eps ? tidy(a, eps) : a, eps ? tidy(b, eps) : b)); } } });
    for (auto &t : T) t.join(); auto s = e; std::sort(s.begin(), s.end()); unsigned ex = 0, bad = 0, ov = 0, ad = 0; for (unsigned g = 0; g < ng; g++) { ex += e[g] < .02; bad += e[g] >= 1e8; ov += e[g] > lim && e[g] < 1e8; ad += adv[g]; if (e[g] > lim && bad + ov < 6) printf("  %s gid %u\n", e[g] >= 1e8 ? "structure differs in" : "too far off in", g); }
    printf("wght %s: identical %u, median %.2f, 99%% %.2f, max %.2f, over %.2f: %u, structure mismatches %u, advance/origin mismatches %u\n", v[w], ex, s[ng / 2], s[ng * 99 / 100], s[ng - 1 - bad], lim, ov, bad, ad); fail |= bad || ov || ad; }
  return fail; }
