// Compare character mapping and shaping of two fonts through HarfBuzz.  usage: shape A.otf B.otf MAP [wght]
// Shapes every character alone, in pairs with its neighbour, and in random strings, in five languages, both
// directions, with default features and with many optional ones; glyph IDs of A are mapped through MAP.
#include <hb.h>
#include <hb-ot.h>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <thread>
#include <vector>
typedef std::vector<uint32_t> V;
int main(int c, char **v) {
  hb_face_t *fa[2]; for (int i = 0; i < 2; i++) { hb_blob_t *b = hb_blob_create_from_file_or_fail(v[1 + i]); if (!b) return 2; fa[i] = hb_face_create(b, 0); }
  V map; { FILE *f = fopen(v[3], "rb"); if (!f) return 2; uint32_t x; while (fread(&x, 4, 1, f) == 1) map.push_back(x); fclose(f); } if (map.empty()) return 2;
  hb_variation_t va = {HB_TAG('w','g','h','t'), c > 4 ? (float) atof(v[4]) : 400.f}; hb_font_t *fo[2]; for (int i = 0; i < 2; i++) { fo[i] = hb_font_create(fa[i]); hb_font_set_variations(fo[i], &va, 1); }
  // characters and variation sequences
  hb_set_t *s[2]; unsigned bad = 0, uvs = 0; for (int i = 0; i < 2; i++) { s[i] = hb_set_create(); hb_face_collect_unicodes(fa[i], s[i]); } if (!hb_set_is_equal(s[0], s[1])) { printf("character sets differ\n"); bad++; }
  V cp; for (hb_codepoint_t u = HB_SET_VALUE_INVALID; hb_set_next(s[0], &u);) { cp.push_back(u); hb_codepoint_t g = 0, h = 0; hb_font_get_nominal_glyph(fo[0], u, &g); hb_font_get_nominal_glyph(fo[1], u, &h); bad += map[g] != h; }
  std::vector<V> texts; hb_set_t *vs[2]; for (int i = 0; i < 2; i++) { vs[i] = hb_set_create(); hb_face_collect_variation_selectors(fa[i], vs[i]); } if (!hb_set_is_equal(vs[0], vs[1])) { printf("selectors differ\n"); bad++; }
  for (hb_codepoint_t w = HB_SET_VALUE_INVALID; hb_set_next(vs[0], &w);) { hb_set_t *q[2]; for (int i = 0; i < 2; i++) { q[i] = hb_set_create(); hb_face_collect_variation_unicodes(fa[i], w, q[i]); } if (!hb_set_is_equal(q[0], q[1])) bad++; for (hb_codepoint_t u = HB_SET_VALUE_INVALID; hb_set_next(q[0], &u);) { texts.push_back({u, w}); uvs++; hb_codepoint_t g = 0, h = 0; hb_font_get_variation_glyph(fo[0], u, w, &g); hb_font_get_variation_glyph(fo[1], u, w, &h); bad += map[g] != h; } }
  printf("characters %zu, variation sequences %u, mapping errors %u\n", cp.size(), uvs, bad);
  for (size_t i = 0; i < cp.size(); i++) { texts.push_back({cp[i]}); if (i + 1 < cp.size()) texts.push_back({cp[i], cp[i + 1]}); }
  std::mt19937 r(1); V small; for (auto u : cp) if (u < 0x3400 || (u >= 0xA960 && u < 0xAC00) || (u >= 0xD7B0 && u < 0xD800) || (u >= 0xF900 && u < 0x20000)) small.push_back(u); V jamo; for (auto u : cp) if (u >= 0x1100 && u < 0x1200) jamo.push_back(u);
  for (int i = 0; i < 30000; i++) { V t; const V &from = i % 3 == 0 ? cp : i % 3 == 1 || jamo.empty() ? small : jamo; for (int k = 0; k < 8; k++) t.push_back(from[r() % from.size()]); texts.push_back(t); }
  const char *lang[] = {"ja", "ko", "zh-hans", "zh-hant", "zh-hant-hk"}; const char *opt[] = {"palt","vpal","halt","vhal","chws","vchw","pwid","fwid","hwid","dlig","ruby","hist","vkna","hkna","vert","vrt2","aalt","trad","smpl","jp78","jp83","jp90","nlck","zero","frac","salt","ss01","titl","tnum","kern","vkrn","ital","locl","ljmo","vjmo","tjmo","calt","liga"};
  std::vector<hb_feature_t> all; for (auto o : opt) all.push_back({hb_tag_from_string(o, -1), 1, 0, (unsigned) -1});
  std::vector<std::vector<hb_feature_t>> sets = {{}}; for (size_t i = 0; i < all.size(); i += 5) sets.push_back({all.begin() + i, all.begin() + std::min(all.size(), i + 5)});
  std::atomic<uint64_t> runs{0}, diff{0}, changed{0}; std::vector<std::thread> T; const unsigned nt = 12;
  for (unsigned t = 0; t < nt; t++) T.emplace_back([&, t] { hb_buffer_t *b[2] = {hb_buffer_create(), hb_buffer_create()}; hb_font_t *f[2]; for (int i = 0; i < 2; i++) f[i] = hb_font_create_sub_font(fo[i]);
    for (size_t i = t; i < texts.size(); i += nt) for (int l = 0; l < 5; l++) for (int d = 0; d < 2; d++) for (size_t q = 0; q < sets.size(); q++) {
      if (q && (i / nt + l + d + q) % 5) continue;    // optional features: a fifth of the combinations for each text
      for (int k = 0; k < 2; k++) { hb_buffer_clear_contents(b[k]); hb_buffer_add_codepoints(b[k], texts[i].data(), texts[i].size(), 0, -1); hb_buffer_set_direction(b[k], d ? HB_DIRECTION_TTB : HB_DIRECTION_LTR); hb_buffer_set_language(b[k], hb_language_from_string(lang[l], -1)); hb_buffer_guess_segment_properties(b[k]); hb_shape(f[k], b[k], sets[q].data(), sets[q].size()); }
      unsigned n, m; auto *x = hb_buffer_get_glyph_infos(b[0], &n), *y = hb_buffer_get_glyph_infos(b[1], &m); auto *p = hb_buffer_get_glyph_positions(b[0], &n), *z = hb_buffer_get_glyph_positions(b[1], &m); bool bad = n != m;
      for (unsigned k = 0; k < n && !bad; k++) bad = map[x[k].codepoint] != y[k].codepoint || x[k].cluster != y[k].cluster || p[k].x_advance != z[k].x_advance || p[k].y_advance != z[k].y_advance || p[k].x_offset != z[k].x_offset || p[k].y_offset != z[k].y_offset;
      hb_codepoint_t g0 = 0; hb_font_get_nominal_glyph(f[0], texts[i][0], &g0); changed += n && x[0].codepoint != g0; runs++; if (bad && diff++ < 5) { fprintf(stderr, "  differs: U+%04X.. (%zu chars) %s dir %d features %zu\n", texts[i][0], texts[i].size(), lang[l], d, q); } } });
  for (auto &t : T) t.join(); printf("shaped %lu runs (%lu with substitutions): %lu differ\n", (unsigned long) runs, (unsigned long) changed, (unsigned long) diff); return bad || diff; }
