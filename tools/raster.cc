// raster WEIGHT PASSES FONT [MAP]: FreeType's average microseconds per glyph, without hinting: to load a glyph, and to render it at 16, 32, 64 and 128 pixels per em; the median of PASSES.
// MAP, written by build.py, has the glyph IDs of the original's glyphs; without it, all glyphs are used.
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_MULTIPLE_MASTERS_H
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <numeric>
#include <vector>
static double now() { timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e6 + t.tv_nsec / 1e3; }
int main(int argc, char **argv) {
  FT_Library lib; FT_Face face; if (argc < 4 || FT_Init_FreeType(&lib) || FT_New_Face(lib, argv[3], 0, &face)) return fprintf(stderr, "can't open the font\n"), 1;
  FT_MM_Var *mm; if (FT_Get_MM_Var(face, &mm)) return fprintf(stderr, "not a variable font\n"), 1; std::vector<FT_Fixed> v(mm->num_axis); for (unsigned i = 0; i < mm->num_axis; i++) v[i] = mm->axis[i].tag == FT_MAKE_TAG('w', 'g', 'h', 't') ? atoi(argv[1]) * 65536 : mm->axis[i].def;
  FT_Set_Var_Design_Coordinates(face, v.size(), v.data()); std::vector<unsigned> g(face->num_glyphs); std::iota(g.begin(), g.end(), 0); if (argc > 4) { FILE *f = fopen(argv[4], "rb"); if (!f) return perror(argv[4]), 1; g.resize(fread(g.data(), 4, g.size(), f)); fclose(f); }
  for (int s : {16, 32, 64, 128}) { FT_Set_Pixel_Sizes(face, 0, s); std::vector<double> L, R; int bad = 0;
    for (int i = 0; i <= atoi(argv[2]); i++) { double l = 0, r = 0; for (unsigned x : g) { double a = now(); bad += !!FT_Load_Glyph(face, x, FT_LOAD_NO_HINTING); double b = now(); bad += !!FT_Render_Glyph(face->glyph, FT_RENDER_MODE_NORMAL); r += now() - b; l += b - a; } if (i) L.push_back(l / g.size()), R.push_back(r / g.size()); }
    std::sort(L.begin(), L.end()); std::sort(R.begin(), R.end()); printf("%3d ppem  load %6.2f  render %6.2f  errors %d\n", s, L[L.size() / 2], R[R.size() / 2], bad); fflush(stdout); }
  return 0; }
