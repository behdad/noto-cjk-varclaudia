// draw FUNCS WEIGHT PASSES FONT [MAP]: processor time in ms to draw every glyph once, without loading the font: the median of PASSES.
// FUNCS: ot (HarfBuzz itself), ft or fontations (skrifa).  MAP, written by build.py, has the glyph IDs of the original's glyphs; without it, all glyphs are drawn.
#include <hb.h>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <numeric>
#include <vector>
int main(int argc, char **argv) {
  if (argc < 5) return 2; hb_face_t *face = hb_face_create_from_file_or_fail(argv[4], 0); if (!face) return perror(argv[4]), 1; hb_font_t *font = hb_font_create(face); if (!hb_font_set_funcs_using(font, argv[1])) return fprintf(stderr, "no font functions %s\n", argv[1]), 1;
  hb_variation_t v{HB_TAG('w', 'g', 'h', 't'), (float)atof(argv[2])}; hb_font_set_variations(font, &v, 1); hb_draw_funcs_t *d = hb_draw_funcs_create(); std::vector<uint32_t> g(hb_face_get_glyph_count(face)); std::iota(g.begin(), g.end(), 0);
  if (argc > 5) { FILE *f = fopen(argv[5], "rb"); if (!f) return perror(argv[5]), 1; g.resize(fread(g.data(), 4, g.size(), f)); fclose(f); }
  int n = atoi(argv[3]); std::vector<double> t; for (int i = 0; i <= n; i++) { timespec a, b; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &a); for (uint32_t x : g) hb_font_draw_glyph(font, x, d, nullptr); clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &b); if (i) t.push_back((b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6); }
  std::sort(t.begin(), t.end()); printf("%.2f\n", t[t.size() / 2]); return 0; }
