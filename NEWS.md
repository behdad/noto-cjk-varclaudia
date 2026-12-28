# What's new

Size of the fonts in each release, and in percent of the original:

| | Sans OTF | Sans TTF | Serif OTF | Serif TTF |
|---|---:|---:|---:|---:|
| 0.6.0 | 9.4 MB, 31% | 10.3 MB, 28% | 12.3 MB, 22% | 13.2 MB, 22% |
| 0.5.2 | 10.0 MB, 32% | 10.8 MB, 30% | 13.1 MB, 24% | 13.9 MB, 23% |
| 0.5.1 | 10.0 MB, 32% | 10.8 MB, 30% | 13.0 MB, 23% | 13.9 MB, 23% |
| 0.5.0 | 10.0 MB, 32% | 10.8 MB, 30% | 13.0 MB, 23% | 13.8 MB, 23% |
| 0.4.0 | 12.0 MB, 39% | 13.5 MB, 37% | 16.7 MB, 30% | 17.5 MB, 29% |
| 0.3.0 | 13.7 MB, 45% | 15.4 MB, 43% | 18.8 MB, 34% | 19.8 MB, 33% |
| 0.2.0 | 15.4 MB, 50% | 17.5 MB, 48% | 21.3 MB, 38% | 22.2 MB, 37% |
| 0.1.0 | 15.4 MB, 50% | 17.5 MB, 48% | 21.3 MB, 38% | 22.9 MB, 38% |
| Original | 30.8 MB | 36.2 MB | 55.4 MB | 59.9 MB |

In all releases, no point of an outline is more than 2 units (of 1000 per em) off at the weights tested. The fonts of
all releases can be downloaded [from GitHub](https://github.com/behdad/noto-cjk-varclaudia/releases).

## 0.6.0 (2026-12-28)

- The OTFs are 5 to 6% smaller than in 0.5.2, and the TTFs 5%. WOFF2 files are 5 to 6% smaller, too.
- They draw a little faster in skrifa, HarfBuzz and FreeType: the OTFs take 1 to 4% less time, and the TTFs 4 to 8%.
- All parts are now trained once more with all their uses, and pulled towards shorter references that some of the uses
  only just miss. Between the rounds, each use can move to a part that has become cheaper for it.
- Building the fonts now needs a processor with AVX2, and takes longer: about 75 minutes for Sans instead of 50, and 95
  for Serif instead of 70. Builds are still reproducible.

## 0.5.2 (2026-12-28)

- Builds are reproducible: with the same machine and software, a build from the original fonts gives the released fonts
  again, byte for byte.
- Sans is 0.2% smaller and Serif 0.5% larger. The fonts draw as fast as before.
- A build takes less time: about 50 minutes for Sans instead of 60, and 70 for Serif instead of 80.

## 0.5.1 (2026-12-26)

- The fonts are built from the published code. Those of 0.5.0 were built just before a last change to it. They are up to
  0.3% larger, and draw as fast.

## 0.5.0 (2026-12-26)

- The fonts are 17 to 22% smaller, and the WOFF2 files 7 to 10%. Sans is now below a third of the original size, and
  Serif below a quarter.
- Many more strokes are drawn two at a time by one part.
- Parts leave out variation data that they can do without.
- Groups of parts, and leftover outlines, that several glyphs have in common are stored once.
- In skrifa, the OTFs draw as fast as before. The TTFs take 4 to 10% longer, which is about as long as in 0.3.0.
- The variation store of the OTFs stays below 65,535 bytes, the most that older tools accept.

## 0.4.0 (2026-12-26)

- The fonts are 11 to 13% smaller, and the WOFF2 files 4 to 6%. Sans is now below 40% of the original size.
- References to parts name only the axes that they need, and all parts are fitted again for that.
- Similar parts are merged.
- `LOCA`, `GVAR` and `CharStrings` end after the last glyph that has an outline. FreeType needs [merge request
  505](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/505) for the TTFs since then, and browsers need
  the current version of [OTS pull request 326](https://github.com/khaledhosny/ots/pull/326).
- The TTFs draw 1 to 6% faster, and the OTFs as fast as before. Shaping takes a little longer, by at most 0.16 ms for
  2,000 characters.

## 0.3.0 (2026-12-26)

- The fonts are 11 to 12% smaller.
- The single strokes outside the shared parts are sorted into classes, such as short dots or long left sweeps, and each
  class gets stroke parts of its own.

## 0.2.0 (2026-12-25)

- The TTFs mix quadratic with cubic curves, which makes Serif 3.0% and Sans 0.4% smaller. The OTFs are the same as in
  0.1.0.

## 0.1.0 (2026-12-25)

- First release: Noto Sans CJK and Noto Serif CJK as `VARC` fonts, each as OTF and TTF, with all characters, regional
  forms, layout features and weights of the originals.
