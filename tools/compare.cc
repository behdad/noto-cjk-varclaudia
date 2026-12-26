// Compare all outlines of two fonts through HarfBuzz.  usage: compare A.otf B.otf nglyphs|MAP wght...
// MAP: file of native uint32s, the glyph ID in B of every glyph in A.
// Contours are matched regardless of order and start point; reports the largest point distance per axis.
#include <hb.h>
#include <hb-ot.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <thread>
#include <vector>
struct P { float x, y; }; struct C { std::string s; std::vector<P> p; bool shut = false; }; typedef std::vector<C> O;
static void mv(hb_draw_funcs_t*, void*d, hb_draw_state_t*, float x, float y, void*) { ((O*)d)->push_back({"", {{x, y}}}); }
static void ln(hb_draw_funcs_t*, void*d, hb_draw_state_t*, float x, float y, void*) { auto &c = ((O*)d)->back(); c.s += 'l'; c.p.push_back({x, y}); }
static void cu(hb_draw_funcs_t*, void*d, hb_draw_state_t*, float a, float b, float e, float f, float x, float y, void*) { auto &c = ((O*)d)->back(); c.s += 'c'; c.p.push_back({a, b}); c.p.push_back({e, f}); c.p.push_back({x, y}); }
static O get(hb_font_t *f, hb_draw_funcs_t *df, unsigned g) {
  O o; hb_font_draw_glyph(f, g, df, &o); O r;
  for (auto &c : o) { while (c.p.size() > 1 && !c.s.empty()) { P a = c.p[0], b = c.p.back(); if (fabs(a.x - b.x) < .01 && fabs(a.y - b.y) < .01) { c.p.pop_back(); c.shut = true; break; } c.s += 'l'; break; } if (c.s.size()) r.push_back(c); }
  return r; }
static float dist(const C &a, const C &b) { // best over start points
  // a closing edge can shrink to nothing at one weight; then put it back before comparing
  if (a.s.size() + 1 == b.s.size() && a.shut) { C x = a; x.s += 'l'; x.p.push_back(x.p[0]); x.shut = false; return dist(x, b); }
  if (b.s.size() + 1 == a.s.size() && b.shut) { C x = b; x.s += 'l'; x.p.push_back(x.p[0]); x.shut = false; return dist(a, x); }
  size_t n = a.p.size(); if (n != b.p.size() || a.s.size() != b.s.size()) return 1e9; float best = 1e9; size_t off = 0;
  for (size_t r = 0; r < b.s.size(); r++) { if (b.s.substr(r) + b.s.substr(0, r) == a.s) { float m = 0; for (size_t i = 0; i < n && m < best; i++) { P q = b.p[(i + off) % n]; m = std::max(m, std::max(std::fabs(a.p[i].x - q.x), std::fabs(a.p[i].y - q.y))); } best = std::min(best, m); } off += b.s[r] == 'l' ? 1 : 3; }
  return best; }
int main(int c, char **v) {
  unsigned ng = atoi(v[3]), nt = 16; std::vector<uint32_t> map; if (FILE *mf = ng ? nullptr : fopen(v[3], "rb")) { uint32_t x; while (fread(&x, 4, 1, mf) == 1) map.push_back(x); fclose(mf); ng = map.size(); } else for (unsigned g = 0; g < ng; g++) map.push_back(g);
  if (!ng) return 2; hb_face_t *fa[2]; for (int i = 0; i < 2; i++) { hb_blob_t *b = hb_blob_create_from_file_or_fail(v[1 + i]); if (!b) return 2; fa[i] = hb_face_create(b, 0); }
  printf("harfbuzz %s; glyphs %u vs %u\n", hb_version_string(), hb_face_get_glyph_count(fa[0]), hb_face_get_glyph_count(fa[1])); bool fail = false;
  for (int w = 4; w < c; w++) { std::vector<float> e(ng); std::vector<int> adv(ng); std::vector<std::thread> T;
    for (unsigned t = 0; t < nt; t++) T.emplace_back([&, t] { hb_draw_funcs_t *df = hb_draw_funcs_create(); hb_draw_funcs_set_move_to_func(df, mv, 0, 0); hb_draw_funcs_set_line_to_func(df, ln, 0, 0); hb_draw_funcs_set_cubic_to_func(df, cu, 0, 0);
      hb_font_t *f[2]; hb_variation_t va = {HB_TAG('w','g','h','t'), (float)atof(v[w])}; for (int i = 0; i < 2; i++) { f[i] = hb_font_create(fa[i]); hb_font_set_variations(f[i], &va, 1); }
      for (unsigned g = t; g < ng; g += nt) { O a = get(f[0], df, g), b = get(f[1], df, map[g]); unsigned h = map[g]; hb_position_t q[4]; hb_font_get_glyph_v_origin(f[0], g, q, q + 1); hb_font_get_glyph_v_origin(f[1], h, q + 2, q + 3);
        adv[g] = hb_font_get_glyph_h_advance(f[0], g) != hb_font_get_glyph_h_advance(f[1], h) || hb_font_get_glyph_v_advance(f[0], g) != hb_font_get_glyph_v_advance(f[1], h) || q[0] != q[2] || q[1] != q[3];
        if (a.size() != b.size()) { e[g] = 1e9; continue; } float m = 0; std::vector<char> used(b.size()); for (auto &x : a) { float best = 1e9; int k = -1; for (size_t j = 0; j < b.size(); j++) if (!used[j]) { float d = dist(x, b[j]); if (d < best) best = d, k = j; } if (k >= 0) used[k] = 1; m = std::max(m, best); } e[g] = m; } });
    for (auto &t : T) t.join(); auto s = e; std::sort(s.begin(), s.end()); unsigned ex = 0, bad = 0, ov = 0, ad = 0; for (unsigned g = 0; g < ng; g++) { ex += e[g] < .02; bad += e[g] >= 1e8; ov += e[g] > 2.02 && e[g] < 1e8; ad += adv[g]; if (e[g] >= 1e8 && bad < 6) printf("  mismatch gid %u\n", g); }
    printf("wght %s: identical %u, median %.2f, 99%% %.2f, max %.2f, over 2.02: %u, structure mismatches %u, advance/origin mismatches %u\n", v[w], ex, s[ng / 2], s[ng * 99 / 100], s[ng - 1 - bad], ov, bad, ad); fail |= bad || ov || ad; }
  return fail; }
