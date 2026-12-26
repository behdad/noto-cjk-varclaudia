// The outline and metrics comparison of compare.cc, through FreeType.  usage: ftcheck A.otf B.otf MAP wght
#define main hbmain
#include "compare.cc"
#undef main
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_OUTLINE_H
#include FT_MULTIPLE_MASTERS_H
static float q(FT_Pos v) { return v / 64.f; }
static int M(const FT_Vector *a, void *d) { ((O*)d)->push_back({"", {{q(a->x), q(a->y)}}}); return 0; }
static int L(const FT_Vector *a, void *d) { ln(0, d, 0, q(a->x), q(a->y), 0); return 0; }
static int K(const FT_Vector *, const FT_Vector *, void *) { return 1; }
static int U(const FT_Vector *a, const FT_Vector *b, const FT_Vector *c, void *d) { cu(0, d, 0, q(a->x), q(a->y), q(b->x), q(b->y), q(c->x), q(c->y), 0); return 0; }
int main(int c, char **v) {
  std::vector<uint32_t> map; if (FILE *f = fopen(v[3], "rb")) { uint32_t x; while (fread(&x, 4, 1, f) == 1) map.push_back(x); fclose(f); } if (map.empty()) return 2; unsigned ng = map.size(), nt = 12; std::vector<float> e(ng); std::vector<char> adv(ng), err(ng); std::vector<std::thread> T; int maj, min, pat; long total = 0;
  for (unsigned t = 0; t < nt; t++) T.emplace_back([&, t] { FT_Library lib; FT_Face f[2]; FT_Init_FreeType(&lib); if (!t) FT_Library_Version(lib, &maj, &min, &pat);
    for (int i = 0; i < 2; i++) { if (FT_New_Face(lib, v[1 + i], 0, &f[i])) { fprintf(stderr, "cannot open %s\n", v[1 + i]); exit(2); } FT_Fixed w[64] = {(FT_Fixed) atoi(v[4]) << 16}; if (FT_Set_Var_Design_Coordinates(f[i], i ? 17 : 1, w) || FT_Set_Char_Size(f[i], 1000 * 64, 1000 * 64, 72, 72)) exit(2); } if (!t) total = f[1]->num_glyphs;
    for (unsigned g = t; g < ng; g += nt) { O o[2]; FT_Pos m[2][3]; for (int i = 0; i < 2; i++) { FT_Outline_Funcs fn = {M, L, K, U, 0, 0}; O r; if (FT_Load_Glyph(f[i], i ? map[g] : g, FT_LOAD_NO_HINTING | FT_LOAD_NO_BITMAP) || FT_Outline_Decompose(&f[i]->glyph->outline, &fn, &r)) { err[g] = 1; continue; } m[i][0] = f[i]->glyph->advance.x; m[i][1] = f[i]->glyph->metrics.vertAdvance; m[i][2] = 0;
        for (auto &x : r) { P a = x.p[0], b = x.p.back(); if (x.p.size() > 1 && a.x == b.x && a.y == b.y) { x.p.pop_back(); x.shut = true; } else x.s += 'l'; if (x.p.size() > 1) o[i].push_back(x); } }
      if (err[g]) continue; adv[g] = m[0][0] != m[1][0] || m[0][1] != m[1][1]; if (o[0].size() != o[1].size()) { e[g] = 1e9; continue; }
      std::vector<char> used(o[1].size()); for (auto &x : o[0]) { float best = 1e9; int k = -1; for (size_t j = 0; j < o[1].size(); j++) if (!used[j]) { float d = dist(x, o[1][j]); if (d < best) best = d, k = j; } if (k >= 0) used[k] = 1; e[g] = std::max(e[g], best); } } });
  for (auto &t : T) t.join(); unsigned bad = 0, ov = 0, ad = 0, er = 0, shown = 0; float mx = 0; for (unsigned g = 0; g < ng; g++) { bad += e[g] >= 1e8; ov += e[g] > 2.05 && e[g] < 1e8; ad += adv[g]; er += err[g]; if (e[g] < 1e8) mx = std::max(mx, e[g]); if ((e[g] >= 1e8 || err[g] || adv[g]) && shown++ < 5) printf("  glyph %u -> %u: %s\n", g, map[g], err[g] ? "load error" : adv[g] ? "advance" : "structure"); }
  printf("FreeType %d.%d.%d, %ld glyphs, wght %s: max %.2f, over 2.05: %u, structure mismatches %u, advance mismatches %u, load errors %u\n", maj, min, pat, total, v[4], mx, ov, bad, ad, er); return bad || ov || ad || er; }
