# Noto CJK VARClaudia

Compact versions of the variable [Noto Sans CJK and Noto Serif CJK](https://github.com/notofonts/noto-cjk)
fonts, built with the `VARC` (variable composites) table of ISO/IEC 14496-22:2026.

The original fonts store every kanji as a full outline. These store about 2,500 shared parts, radicals such
as 氵 or 木 and single strokes, and describe each kanji as adjusted parts placed next to each other, on average 9 in
Sans and 11 in Serif.

| | Original | VARClaudia | | Original WOFF2 | VARClaudia WOFF2 | |
|---|---:|---:|---:|---:|---:|---:|
| Noto Sans CJK JP, OTF | 30,766,960 | 13,723,048 | 44.6% | 13,502,912 | 8,559,576 | 63.4% |
| Noto Sans CJK JP, TTF | 36,174,296 | 15,446,444 | 42.7% | 14,266,772 | 9,107,256 | 63.8% |
| Noto Serif CJK JP, OTF | 55,409,748 | 18,772,644 | 33.9% | 19,762,528 | 11,063,724 | 56.0% |
| Noto Serif CJK JP, TTF | 59,929,612 | 19,830,420 | 33.1% | 21,615,080 | 11,728,448 | 54.3% |

Sizes are in bytes. **The price is speed:** the OTFs take 6 to 10 times as long to draw as the original OTFs, and the
TTFs 5 to 7 times as long as the original TTFs ([details](#speed)).

The OTF and the TTF are built from the same parts, within the same error limit. **The TTF is the better choice**,
because it draws about twice as fast as the OTF.

**[Try them in the browser](https://behdad.github.io/noto-cjk-varclaudia/)** (needs a custom Chromium build, see below; others
show images) or [download the fonts](https://github.com/behdad/noto-cjk-varclaudia/releases/latest).

**What stays the same:** the characters, variation sequences, widths, vertical origins, layout features and weight
range. Each font has the forms for Japan, Korea, China, Taiwan and Hong Kong, selected by the language of the text;
Japanese is the default.

**What changes:** no point of any outline moves by more than 2 units (of 1000 per em) at the weights tested. In the TTF,
this is measured along the curves, because some cubic curves become quadratic. Glyph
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
| skrifa 0.50 (development version), used by Chrome | yes | yes |

At those weights, all three draw the same outlines to within 0.01 units. For the OTFs, skrifa needs
[fontations PR 2599](https://github.com/googlefonts/fontations/pull/2599): without it, coordinates are rounded down to
whole units. The FreeType 2.15.0 release drops the fractions too; the development version keeps them.

The demo page was also tested in a custom Chromium build with
[CL 9046265](https://chromium-review.googlesource.com/c/chromium/src/+/9046265/1) and the patches it lists, with all four
WOFF2 files. Stock browsers reject the fonts. In that build, without hinting, a page of 1,000 characters at weight 250
was compared with the same page in the original font: at most 0.0006% of the pixels differ by more than half the range
from white to black. The original OTF and TTF differ from each other by as much. The original Sans TTF was moved by one
pixel for this, because its line metrics differ (see below).

The fonts have no hinting of their own: no `CFF2` stem hints and no TrueType instructions. Where hinting is on, as it is
by default on Linux, skrifa draws `VARC` glyphs through its automatic hinter. That needs
[fontations PR 2597](https://github.com/googlefonts/fontations/pull/2597): without it, the OTFs lose the kanji that have
no charstring, 2,503 in Sans and 2,839 in Serif. The TTFs are not affected.

FreeType does not read `VORG`, so its vertical origins differ from the other two, for the original OTF as well. For
vertical text it needs [merge request 504](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/504):
without it, the vertical bearings of all glyphs built by `VARC` are 0, and most kanji are misplaced.

The Sans fonts take their line metrics from the original OTF (ascender 1160, descender −288). The original Sans TTF has
1000 and −200 in `hhea`, so lines of text sit differently than with that file.

## The name

VARClaudia is `VARC` plus Claude: the fonts are the work of [Claude](https://www.anthropic.com/claude), Anthropic's AI
model. They revive the idea of [smarties](https://github.com/googlefonts/smarties), which works out shared, variable
parts from the finished outlines of a font. smarties did that for Hangul. For kanji it got stuck on compatibility: the
same radical is drawn with its strokes in a different order from one character to the next. Here Claude matched them
up, partly by looking at the glyphs, and then shaped the conversion around these two fonts instead of keeping it
general.

So the fonts are the deliverable, and the scripts are the scratchpad they were made on.

## How it works

`build.sh` runs these steps; each script starts with a description of its arguments.

1. **`tools/extract.py`** reads the contours of all glyphs at the lightest and boldest weight. The originals
   mostly draw strokes as separate, overlapping contours, so a radical is simply a subset of a glyph's contours.
2. **`tools/labels.py`** finds the character each glyph stands for, including unencoded regional variants.
3. **`tools/parse.py`** decides which contours belong to which part. It uses the decompositions in `data/ids.txt`
   (Hangul syllables are split into their letters) and learns from the whole font what each part looks like and where
   it sits.
4. **`tools/choose.py`** (with `tools/fit.py`) builds a model for each part: an average shape plus up to 16 ways to
   deform it. The ways come from an SVD of its occurrences (1,200 of them for the most common parts) and are then
   refitted with more weight on the points that are furthest off, because what counts is the *largest* error, not the
   average one. Light and bold are fitted together, so a kanji needs no variation data of its own. The contours of a
   part are joined only as long as that saves bytes, so a part that varies too much for 16 axes stays in several pieces.
   For each glyph, the script then picks the cheapest combination of parts, single strokes and leftover original
   contours, and drops parts that don't pay for themselves. The prices of references and of leftover contours are real
   bytes, in `VARC` and `CFF2`; those of the parts' own outlines are estimates.
5. **`tools/strokes.py`** fits the single strokes a second time. `choose.py` needs a price for every contour before it
   picks the parts, so it fits its stroke parts per kind of contour, over the whole font. The strokes that end up
   outside the parts are a narrower set: dots, sweeps and bars of every direction and length. The script sorts them
   into classes with the hand-made table `data/stroke-classes.tsv`: sweeps and dots by direction and length, bars and
   boxes by thickness and length, hooks by width and height, and in Sans corner shapes by the way they turn. Each class
   gets stroke parts of its own, fitted with the same code and the same limit. A reference to a single stroke then
   takes 18.0 bytes on average in Sans and 17.6 in Serif; 1.1% and 1.4% of all contours keep an outline of their own.
6. **`tools/build.py`** writes the font. The deformations become 16 hidden axes, `C000` to `C015`, which all parts
   share; the parts are ordinary variable glyphs, stored in `CFF2` in the OTF, and as cubic and quadratic
   curves in `GLYF` and `GVAR` in the TTF. It then renumbers the glyphs: first those that are not
   1000 units wide or have other unusual metrics, such as Latin and Hangul, then the parts, so that references to them
   fit in two bytes, then glyphs without a character, then the rest by character, which keeps `cmap` small. Only kanji
   that have no outline of their own and that no layout table mentions get glyph IDs beyond 64k, so `GSUB` and `GPOS`
   stay 16-bit.
7. **The checks** compare both files with the original OTF through HarfBuzz: `tools/compare.cc` compares every contour
   and all metrics, and `tools/shape.cc` compares character mapping and about 3.5 million shaping results in five
   languages. `compare` then checks that FreeType and skrifa draw the new fonts as HarfBuzz does. Any difference above
   the limit fails the build. `package.sh` also runs `tools/bounds.py`, which checks the bounding boxes and side
   bearings of the TTFs.

## `CFF2` or `GLYF`

A part has up to 16 axes, each in two directions, alone and combined with the weight. That makes 33 variation regions
per part on average. The parts that are used most have more, so a part drawn for a kanji has about 50. The kanji sets
only some of the axes, on average 8.7 per part in Sans and 8.1 in Serif.

- In `CFF2`, a glyph lists the deltas of all regions before each `blend` operator, so a renderer has to read them all,
  even those multiplied by zero. Drawing all Sans glyphs means reading 546 million numbers, against 22 million in the
  original; about 64% of them have no effect.
- In `GVAR`, each region's deltas are a separate block with a known size, so a renderer skips the ones it doesn't need.
- `CFF2` is smaller, by 1.7 MB for Sans and 1.1 MB for Serif: each region costs 4 bytes per glyph in `GVAR`, points
  take a flag byte in `GLYF`, and there are two offset tables instead of one.

Other findings:

- `GLYF` can mix cubic and quadratic curves. `tools/quad.py` replaces a cubic by one quadratic wherever all uses stay
  within the limits: 2 units, or 1 for outlines that are not split into parts. It fits the control point to the error
  that is left in each use. This saves 0.3% for Sans and 2.5% for Serif, at the same speed. In the parts, 11% and 32% of
  the cubics qualify. Limits of 2.5 or 3 units would drop only 1–4% more of the parts' data.
- Tighter region lists would not help `CFF2` much. Each part already lists only the regions it uses. Of its deltas, 17%
  (Sans) and 31% (Serif) are zero, but one list per contour would save less than 1% of them, because nearly every region
  moves every contour, and the lists would take more bytes than that. Even one list per number would save only 0.1 and
  0.6 MB, counting 3 bytes to select each list but not the lists themselves, and 18% and 31% of the numbers read. The
  rest of the waste is in axes that a kanji leaves at zero, which only skipping can avoid.
- Leaving out `GVAR` deltas that can be interpolated from their neighbours saves 2.3% for Sans and 0.8% for Serif (1.5%
  and 0.1% in WOFF2), but makes drawing 22–40% slower. The fonts contain all deltas; `iup` as an argument of
  `tools/build.py` makes the smaller version.
- fontTools' `OPTIMIZE_FONT_SPEED` makes the OTFs 7–8% larger and changes the drawing time by less than 1%. It is off.
- The TTFs keep `VORG`, which HarfBuzz and skrifa use for TrueType outlines too.

## Speed

Time to draw every glyph once at weight 400, without rasterizing, in milliseconds on one core of a Ryzen 9 5900X:

| | | Original OTF | VARClaudia OTF | | Original TTF | VARClaudia TTF | |
|---|---|---:|---:|---:|---:|---:|---:|
| Sans | HarfBuzz | 98 | 944 | 9.7× | 71 | 496 | 7.0× |
| | FreeType | 261 | 1,551 | 5.9× | 130 | 671 | 5.1× |
| | skrifa | 160 | 1,339 | 8.4× | 107 | 693 | 6.5× |
| Serif | HarfBuzz | 179 | 1,391 | 7.8× | 106 | 659 | 6.2× |
| | FreeType | 393 | 2,259 | 5.7× | 196 | 916 | 4.7× |
| | skrifa | 292 | 1,986 | 6.8× | 159 | 904 | 5.7× |

These are medians of seven runs of HarfBuzz's `hb-draw-all`, made with `tools/bench.py`, with the
[changes below](#changes-in-the-renderers) in all three renderers. The VARClaudia fonts have about 2,500 glyphs more, the
parts, which are also drawn. The original TTFs have quadratic curves.

Drawing is slower because a kanji is put together from 9 or 11 parts on average, and each part is interpolated along
axes of its own.

Rasterizing takes up to 8% longer than for the original at 16 pixels, and up to 16% longer at 128 pixels.
FreeType, average microseconds per glyph, unhinted, at weight 400 (medians of three runs of `ftbench`):

| | Load | Render 16 px | 32 px | 64 px | 128 px |
|---|---:|---:|---:|---:|---:|
| Sans, original OTF | 3.6 | 3.6 | 5.9 | 9.7 | 16.5 |
| Sans, original TTF | 1.4 | 3.8 | 6.0 | 9.7 | 15.9 |
| Sans, VARClaudia OTF | 22.5 | 3.9 | 6.2 | 10.3 | 17.7 |
| Sans, VARClaudia TTF | 9.5 | 3.8 | 5.9 | 9.9 | 17.0 |
| Serif, original OTF | 5.4 | 4.9 | 8.1 | 13.6 | 23.5 |
| Serif, original TTF | 2.0 | 5.0 | 8.0 | 13.6 | 23.1 |
| Serif, VARClaudia OTF | 32.7 | 5.2 | 8.5 | 14.9 | 27.3 |
| Serif, VARClaudia TTF | 13.0 | 5.2 | 8.4 | 14.8 | 26.9 |

Decoding a whole WOFF2 file with Google's `woff2` library (`tools/unwoff.cc`), and the same per glyph in the font:

| | Original OTF | VARClaudia OTF | Original TTF | VARClaudia TTF |
|---|---:|---:|---:|---:|
| Sans | 115 ms, 1.75 µs | 66 ms, 0.98 µs | 177 ms, 2.70 µs | 71 ms, 1.04 µs |
| Serif | 193 ms, 2.95 µs | 87 ms, 1.27 µs | 293 ms, 4.47 µs | 93 ms, 1.36 µs |

So with FreeType, the time saved in decoding the TTF pays for the slower loading of the first 13,100 (Sans) or
18,300 (Serif) different glyphs.

## Changes in the renderers

This work led to the following changes. The speeds and checks in this document are with all of them except 504, which
changes neither the outlines nor the widths of these fonts.

| | | |
|---|---|---|
| HarfBuzz | [7072](https://github.com/harfbuzz/harfbuzz/pull/7072) | reads runs of numbers in a `CFF2` charstring at once, and skips the regions that a glyph leaves at zero |
| | [7074](https://github.com/harfbuzz/harfbuzz/pull/7074) | rules out such regions faster in `GVAR` |
| FreeType | [499](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/499) | the same two changes for `CFF2` as in HarfBuzz |
| | [500](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/500), [503](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/503) | faster `GVAR` deltas, and less recalculation for the widths of the parts |
| | [497](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/497) | prefers `HMTX` and `VMTX` to `hmtx` and `vmtx` in fonts without `GLYF` too, if a font has both |
| | [498](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/498) | supports `FDSelect` format 4, for `CFF2` fonts with more than 65,535 charstrings and several font dictionaries |
| | [501](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/501), [502](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/502) | fix two bugs in loading version 2 of `avar` |
| | [504](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/504) | sets the vertical bearings of glyphs built by `VARC`, and corrects their widths if these vary |
| skrifa | [2598](https://github.com/googlefonts/fontations/pull/2598), [2600](https://github.com/googlefonts/fontations/pull/2600) | the same two changes for `CFF2` as in HarfBuzz |
| | [2601](https://github.com/googlefonts/fontations/pull/2601) | faster `GVAR` deltas |
| | [2599](https://github.com/googlefonts/fontations/pull/2599) | keeps the fractions of interpolated `CFF2` coordinates, as FreeType does |
| | [2597](https://github.com/googlefonts/fontations/pull/2597) | gives kanji without a charstring to the automatic hinter |

The changes for speed don't alter any outline. HarfBuzz and FreeType draw the same outlines without their changes,
only more slowly. 497, 498, 501 and 502 make a difference only for other fonts.

ISO/IEC 14496-22:2026 allows `HMTX` and `VMTX` only next to `GLYF`. The OTFs use them with `CFF2`, as
[proposed for the standard](https://github.com/harfbuzz/boring-expansion-spec/issues/183).

## Building

You need Linux, Python 3 with NumPy and SciPy, a C++17 compiler, a recent development version of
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
Fontations. The OTFs pass them only with a FreeType newer than 2.15.0 and with fontations PR 2599. Set `FREETYPE` to
the folder of a `libfreetype` to use that one instead of the installed one.

The fonts go to `fonts/` and intermediate files to `work/` (about 750 MB); git ignores both. To start from a later
step, name it: `./build.sh Sans build` rebuilds the font from the saved fit. The `choose` step takes 7 to 9 minutes
on a 12-core machine; the others are much faster. `JOBS` sets the number of worker processes for `choose`, `strokes` and
`build`, but not for the other steps.

`./proof.sh` renders the samples above (it also needs ImageMagick), and `./package.sh` repeats the checks and stages
the release files in `dist/` (it also needs the Python module `brotli`).

## Data

- `data/ids.txt`: character decompositions from the [CJKVI database](https://github.com/cjkvi/cjkvi-ids), which is
  based on the CHISE IDS database.
- `data/contour-orders-Sans.tsv`: the orders in which each part's strokes are drawn. The same radical is often drawn
  in several orders, which the fitting matches up by itself. Generated by `tools/orders.py` for study; the build reads
  neither this table nor the notes.
- `data/contour-order-notes.tsv`: notes from looking at those orders by eye, including cases where `parse.py` splits
  a character wrongly. `orders.py` merges them into the table. So far these cover 144 rows, for the most common Sans
  parts; Serif has no table yet.
- `data/stroke-classes.tsv`: the classes into which `tools/strokes.py` sorts the single strokes, for both families.
  Written by hand after looking at the strokes that are left outside the parts.

## Status

- The goal is 40% of the original size, before WOFF2. Sans is still short of it. `VARC` is two thirds of the Sans OTF;
  61% of its references are to single strokes, and 6,282 Sans glyphs still carry some outline of their own.
- The parts are chosen before the single strokes are fitted a second time, so against stroke prices that are too high.
- The parts were chosen by their size in `CFF2`; choosing them separately for the TTF could make it smaller.

## Licenses

The scripts use the [MIT License](LICENSE). The fonts are derived from [Noto CJK](https://github.com/notofonts/noto-cjk),
© Adobe, and use the [SIL Open Font License 1.1](OFL.txt). `data/ids.txt` comes from the CJKVI database and is
distributed under the GPLv2.
