# Noto CJK VARClaudia

Compact versions of the variable [Noto Sans CJK and Noto Serif CJK](https://github.com/notofonts/noto-cjk)
fonts, built with the `VARC` (variable composites) table of ISO/IEC 14496-22:2026.

The original fonts store every kanji as a full outline. These store about 2,100 shared parts, mostly radicals
such as 氵 or 木, and describe each kanji as a few adjusted parts placed next to each other.

| | Original | VARClaudia | | Original WOFF2 | VARClaudia WOFF2 | |
|---|---:|---:|---:|---:|---:|---:|
| Noto Sans CJK JP, OTF | 30,766,960 | 15,390,344 | 50.0% | 13,502,912 | 9,464,488 | 70.1% |
| Noto Sans CJK JP, TTF | 36,174,296 | 17,533,024 | 48.5% | 14,266,772 | 10,178,904 | 71.3% |
| Noto Serif CJK JP, OTF | 55,409,748 | 21,313,112 | 38.5% | 19,762,528 | 12,396,684 | 62.7% |
| Noto Serif CJK JP, TTF | 59,929,612 | 22,891,796 | 38.2% | 21,615,080 | 13,290,052 | 61.5% |

Sizes are in bytes. The OTF and the TTF have the same shapes; **the TTF is the better choice**, because it is
much [faster to draw](#speed).

**[Try them in the browser](https://behdad.github.io/noto-cjk-varclaudia/)** (needs a custom Chromium build, see below; others
show images) or [download the fonts](https://github.com/behdad/noto-cjk-varclaudia/releases/latest).

**What stays the same:** the characters, variation sequences, widths, vertical origins, layout features and weight
range. Each font has the forms for Japan, Korea, China, Taiwan and Hong Kong, selected by the language of the text;
Japanese is the default.

**What changes:** no point of any outline moves by more than 2 units (of 1000 per em) at the weights tested. Glyph
IDs differ from the original.

![Noto Sans CJK JP VARClaudia at three weights](proofs/Sans.png)

![Noto Serif CJK JP VARClaudia at three weights](proofs/Serif.png)

## Using the fonts

The files are `NotoSansCJKjp-VARClaudia-VF` and `NotoSerifCJKjp-VARClaudia-VF`, each as `.otf` and `.ttf`. Their
family names are “Noto Sans CJK JP VARClaudia” and “Noto Serif CJK JP VARClaudia”, so they can be installed next to
the originals. Install either the OTF or the TTF, not both.

They need a renderer that supports `VARC` and fonts with more than 65,535 glyphs. There is no fallback for older
software: the fonts have `MAXP`, `HHEA`, `HMTX`, `VHEA` and `VMTX` but not their lower-case counterparts, and `cmap`
has no format 4 subtable.

Every glyph was checked at four weights in these renderers:

| Renderer | OTF | TTF |
|---|---|---|
| HarfBuzz 15.2 | yes | yes |
| FreeType 2.15 (development version) | yes | yes |
| skrifa 0.50, used by Chrome | yes, but rounds coordinates down to whole units | yes |

The demo page was also tested in a custom Chromium build with
[CL 9046265](https://chromium-review.googlesource.com/c/chromium/src/+/9046265/1) and the patches it lists, with all four
WOFF2 files. Stock browsers reject the fonts.

FreeType does not read `VORG`, so its vertical origins differ from the other two, for the original OTF as well.

## How it works

`build.sh` runs these steps; each script starts with a description of its arguments.

1. **`tools/extract.py`** reads the contours of all glyphs at the lightest and boldest weight. The originals
   mostly draw strokes as separate, overlapping contours, so a radical is simply a subset of a glyph's contours.
2. **`tools/labels.py`** finds the character each glyph stands for, including unencoded regional variants.
3. **`tools/parse.py`** decides which contours belong to which part. It uses the decompositions in `data/ids.txt`
   (Hangul syllables are split into their letters) and learns from the whole font what each part looks like and where
   it sits.
4. **`tools/choose.py`** (with `tools/fit.py`) builds a model for each part: an average shape plus up to 16 ways to
   deform it, found with a weighted SVD of all its occurrences. Light and bold are fitted together, so a kanji needs
   no variation data of its own. Fitting minimizes the *largest* error rather than the average one. Parts that would
   need more than 16 axes are split into pieces. For each glyph, the script then picks the cheapest combination of
   parts, single strokes and leftover original contours, and drops parts that don't pay for themselves.
5. **`tools/build.py`** writes the font. The deformations become 16 hidden axes, `C000` to `C015`, which all parts
   share; the parts are ordinary variable glyphs, stored in `CFF2` in the OTF, and as cubic curves in
   `GLYF` and `GVAR` in the TTF. It then renumbers the glyphs: special ones first, then
   the parts, so that references to them fit in two bytes, then kanji by character, which keeps `cmap` small. Only
   kanji that no layout table mentions get glyph IDs beyond 64k, so `GSUB` and `GPOS` stay 16-bit.
6. **The checks** compare the result with the original through HarfBuzz: `tools/compare.cc` compares every contour
   and all metrics, and `tools/shape.cc` compares character mapping and about 3.5 million shaping results in five
   languages. `compare` then checks that FreeType and skrifa draw the new fonts as HarfBuzz does. Any difference above
   the limit fails the build. `tools/bounds.py` checks the bounding boxes and side bearings of the TTFs.

## `CFF2` or `GLYF`

A part has about 50 variation regions: up to 16 axes, each in two directions, alone and combined with the weight. A
kanji uses only some of them, on average about 10 axes per part.

- In `CFF2`, a glyph lists the deltas of all regions before each `blend` operator, so a renderer has to read them all,
  even those multiplied by zero. Drawing all Sans glyphs means reading 538 million numbers, against 22 million in the
  original; about 60% of them have no effect.
- In `GVAR`, each region's deltas are a separate block with a known size, so a renderer skips the ones it doesn't need.
- `CFF2` is smaller, by 2.1 MB for Sans and 1.6 MB for Serif: each region costs 4 bytes per glyph in `GVAR`, points
  take a flag byte in `GLYF`, and there are two offset tables instead of one.

Other findings:

- Leaving out `GVAR` deltas that can be interpolated from their neighbours saves 1–2% (at most 1.4% in WOFF2) but makes drawing 13–34% slower.
  The fonts contain all deltas; `iup` as an argument of `tools/build.py` makes the smaller version.
- fontTools' `OPTIMIZE_FONT_SPEED` does not make the OTF faster, and makes the Sans OTF 15% larger. It is off.
- The TTFs keep `VORG`, which HarfBuzz and skrifa use for TrueType outlines too.

## Speed

Time to draw every glyph once at weight 400, without rasterizing, in milliseconds on one core of a Ryzen 9 5900X:

| | | Original OTF | VARClaudia OTF | | Original TTF | VARClaudia TTF | |
|---|---|---:|---:|---:|---:|---:|---:|
| Sans | HarfBuzz | 167 | 2,643 | 15.8× | 74 | 651 | 8.8× |
| | FreeType | 318 | 2,723 | 8.6× | 145 | 1,135 | 7.8× |
| | skrifa | 177 | 3,272 | 18.5× | 117 | 916 | 7.9× |
| Serif | HarfBuzz | 317 | 4,150 | 13.1× | 110 | 846 | 7.7× |
| | FreeType | 493 | 4,117 | 8.3× | 220 | 1,499 | 6.8× |
| | skrifa | 333 | 5,117 | 15.4× | 173 | 1,185 | 6.9× |

These are medians of three runs of HarfBuzz's `hb-draw-all`, made with `tools/bench.py`. The VARClaudia fonts have about
2,100 glyphs more, the parts, which are also drawn. The original TTFs have quadratic curves.

Rasterizing costs the same as for the original at small sizes, and up to 25% more at 128 pixels. FreeType, average
microseconds per glyph, unhinted, at weight 400 (`ftbench`):

| | Load | Render 16 px | 32 px | 64 px | 128 px |
|---|---:|---:|---:|---:|---:|
| Sans, original OTF | 4.4 | 3.9 | 6.3 | 10.4 | 17.7 |
| Sans, original TTF | 1.5 | 3.9 | 6.2 | 10.3 | 17.1 |
| Sans, VARClaudia OTF | 40.3 | 4.2 | 6.7 | 11.5 | 20.1 |
| Sans, VARClaudia TTF | 16.2 | 4.1 | 6.6 | 11.1 | 19.7 |
| Serif, original OTF | 6.7 | 5.2 | 8.4 | 14.5 | 25.0 |
| Serif, original TTF | 2.3 | 5.3 | 8.5 | 14.5 | 24.7 |
| Serif, VARClaudia OTF | 59.8 | 5.6 | 9.3 | 16.5 | 30.7 |
| Serif, VARClaudia TTF | 21.4 | 5.6 | 9.3 | 16.5 | 31.0 |

Decoding a whole WOFF2 file with Google's `woff2` library (`tools/unwoff.cc`), and the same per glyph in the font:

| | Original OTF | VARClaudia OTF | Original TTF | VARClaudia TTF |
|---|---:|---:|---:|---:|
| Sans | 115 ms, 1.75 µs | 75 ms, 1.11 µs | 176 ms, 2.69 µs | 81 ms, 1.20 µs |
| Serif | 193 ms, 2.94 µs | 99 ms, 1.47 µs | 295 ms, 4.50 µs | 105 ms, 1.56 µs |

So with FreeType, the time saved in decoding the TTF pays for the slower loading of the first 6,500 (Sans) or 9,900
(Serif) different glyphs.

## Building

You need Linux, Python 3 with NumPy, a C++17 compiler, a recent development version of
[fontTools](https://github.com/fonttools/fonttools), and a [HarfBuzz](https://github.com/harfbuzz/harfbuzz) checkout
built in its `build` folder. [sources.txt](sources.txt) lists the revisions used.

```sh
# Adjust these paths to match your checkouts.
export FONTTOOLS="$HOME/fonttools"
export HARFBUZZ="$HOME/harfbuzz"

git clone --depth 1 https://github.com/notofonts/noto-cjk
./build.sh Sans
./build.sh Serif
```

Each command builds and checks an OTF and a TTF. The renderer checks need a HarfBuzz built with FreeType and
Fontations; set `FREETYPE` to the folder of a `libfreetype` to use that one instead of the installed one.

The fonts go to `fonts/` and intermediate files to `work/` (about 600 MB); git ignores both. To start from a later
step, name it: `./build.sh Sans build` rebuilds the font from the saved fit. The `choose` step takes several
minutes on a 24-core machine; the others are much faster.

`./proof.sh` renders the samples above (it also needs ImageMagick), and `./package.sh` repeats the checks and stages
the release files in `dist/`.

## Data

- `data/ids.txt`: character decompositions from the [CJKVI database](https://github.com/cjkvi/cjkvi-ids), which is
  based on the CHISE IDS database.
- `data/contour-orders-Sans.tsv`: the orders in which each part's strokes are drawn. The same radical is often drawn
  in several orders, which the fitting has to match up. Generated by `tools/orders.py`.
- `data/contour-order-notes.tsv`: notes from looking at those orders by eye, including cases where `parse.py` splits
  a character wrongly. `orders.py` merges them into the table. So far these cover 144 rows, for the most common Sans
  parts; Serif has no table yet.

## Status

- Sans is still short of the 40% size target. The most promising step is better splitting: 25,284 Sans glyphs still
  carry some outline of their own, and many references are to single strokes.
- The parts were chosen by their size in `CFF2`; choosing them separately for the TTF could make it smaller.

## Licenses

The scripts use the [MIT License](LICENSE). The fonts are derived from [Noto CJK](https://github.com/notofonts/noto-cjk),
© Adobe, and use the [SIL Open Font License 1.1](OFL.txt). `data/ids.txt` comes from the CJKVI database and is
distributed under the GPLv2.
