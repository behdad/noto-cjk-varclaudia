// Time decoding WOFF2 in memory.  usage: unwoff REPEATS FONT.woff2...
// c++ -O2 unwoff.cc -lwoff2dec
#include <woff2/decode.h>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>
static unsigned glyphs(const std::string &f) { // from MAXP or maxp
  auto u = [&](size_t o, int n) { unsigned v = 0; while (n--) v = v << 8 | (unsigned char)f[o++]; return v; }; unsigned r = 0;
  for (unsigned i = 0, n = u(4, 2); i < n; i++) { size_t e = 12 + 16 * i; std::string t = f.substr(e, 4); if (t == "MAXP") return u(u(e + 8, 4) + 4, 3); if (t == "maxp") r = u(u(e + 8, 4) + 4, 2); }
  return r; }
int main(int c, char **v) {
  for (int i = 2; i < c; i++) {
    std::ifstream f(v[i], std::ios::binary); std::string in((std::istreambuf_iterator<char>(f)), {}), out; const uint8_t *d = (const uint8_t *)in.data(); std::vector<double> t; bool ok = true;
    for (int k = 0; k < atoi(v[1]) + 1; k++) { out.assign(woff2::ComputeWOFF2FinalSize(d, in.size()), 0); woff2::WOFF2StringOut o(&out); o.SetMaxSize(256 << 20); clock_t s = clock(); ok &= woff2::ConvertWOFF2ToTTF(d, in.size(), &o); out.resize(o.Size()); if (k) t.push_back(1000. * (clock() - s) / CLOCKS_PER_SEC); }
    std::sort(t.begin(), t.end()); double m = t[t.size() / 2]; unsigned n = glyphs(out); printf("%s %-40s %9zu -> %9zu bytes  %6.1f ms  %u glyphs  %.2f us per glyph\n", ok ? "ok  " : "FAIL", std::string(v[i]).substr(std::string(v[i]).rfind('/') + 1).c_str(), in.size(), out.size(), m, n, m * 1000 / n); }
}
