# Noto CJK VARClaudia

Compact versions of the variable [Noto Sans CJK and Noto Serif CJK](https://github.com/notofonts/noto-cjk)
fonts, built with the `VARC` (variable composites) table of ISO/IEC 14496-22:2026.

The original fonts store every kanji as a full outline. These store shared parts, radicals such as 氵 or 木 and single
strokes: 2,444 in Sans and 2,249 in Serif. Each kanji is described as adjusted parts placed next to each other, on
average 9 in Sans and 11 in Serif.

| | Original | VARClaudia | | Original WOFF2 | VARClaudia WOFF2 | |
|---|---:|---:|---:|---:|---:|---:|
| Noto Sans CJK JP, OTF | 30,766,960 | 11,950,904 | 38.8% | 13,502,912 | 8,067,864 | 59.7% |
| Noto Sans CJK JP, TTF | 36,174,296 | 13,477,736 | 37.3% | 14,266,772 | 8,656,700 | 60.7% |
| Noto Serif CJK JP, OTF | 55,409,748 | 16,661,872 | 30.1% | 19,762,528 | 10,597,812 | 53.6% |
| Noto Serif CJK JP, TTF | 59,929,612 | 17,493,892 | 29.2% | 21,615,080 | 11,268,756 | 52.1% |

Sizes are in bytes. **The price is speed:** the OTFs take 6 to 10 times as long to draw as the original OTFs, and the
TTFs 5 to 7 times as long as the original TTFs ([details](#speed)).

The OTF and the TTF are built from the same parts, within the same error limit. **The TTF is the better choice**,
because it draws 2 to 2.5 times as fast as the OTF.

**[Try them in the browser](https://behdad.github.io/noto-cjk-varclaudia/)** (needs a custom Chromium build, see below;
others show images) or [download the fonts](https://github.com/behdad/noto-cjk-varclaudia/releases/latest).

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

Every glyph was checked at four weights in these renderers, with the [changes](#changes-in-the-renderers) that came out
of this work:

| Renderer | OTF | TTF |
|---|---|---|
| HarfBuzz 15.2 (development version) | yes | yes |
| FreeType 2.15 (development version) | yes | yes |
| skrifa 0.50 (development version), used by Chrome | yes | yes |

At those weights, all three draw the same outlines to within 0.02 units. FreeType 2.15.0, the last release, is not
enough: in the TTFs it leaves nearly all glyphs made of parts empty, and in the OTFs it drops the fractions of
coordinates.

The fonts were also tested in a custom Chromium build with an earlier state of [this
change](https://chromium-review.googlesource.com/c/chromium/src/+/9046265) and of the patches it lists. Stock browsers
reject them. In that build, without hinting, a page of 1,000 characters at weight 250 was compared with the same page in
the original font: at most 0.0006% of the pixels differ by more than half the range from white to black. The original
OTF and TTF differ from each other by as much. The original Sans TTF was moved by one pixel for this, because its line
metrics differ (see below). The build still had an older version of OTS, the sanitizer for web fonts, which rejects the
TTFs, so these were passed through the [current one](https://github.com/khaledhosny/ots/pull/326) first. That one
writes `LOCA` at full length, so the short `LOCA` has not been tested in Chromium itself.

The fonts have no hinting of their own: no `CFF2` stem hints and no TrueType instructions. Where hinting is on, as it is
by default on Linux, skrifa draws `VARC` glyphs through its automatic hinter.

FreeType does not read `VORG`, so its vertical origins differ from the other two, for the original OTF as well.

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
   (Hangul syllables are split into their letters) and learns from the whole font which contours each part consists of.
4. **`tools/choose.py`** (with `tools/fit.py`) builds a model for each part: an average shape plus up to 16 ways to
   deform it. The ways come from an SVD of its occurrences (1,200 of them for the most common parts) and are then
   refitted with more weight on the points that are furthest off, because what counts is the *largest* error, not the
   average one. Light and bold are fitted together, so a kanji needs no variation data of its own. The contours of a
   part are joined only as long as that saves bytes, so a part that varies too much for 16 axes stays in several pieces.
   For each glyph, the script then picks the cheapest combination of parts, single strokes and leftover original
   contours, and drops parts that don't pay for themselves. The prices of references and of leftover contours are real
   bytes, in `VARC` and `CFF2`; those of the parts' own outlines are estimates.
5. **`tools/strokes.py`** fits the common kinds of single strokes a second time. `choose.py` needs a price for every
   contour before it picks the parts, so it fits its stroke parts per kind of contour, over the whole font. The strokes
   that end up outside the parts are a narrower set: dots, sweeps and bars of every direction and length. The script
   sorts them into classes with the hand-made table `data/stroke-classes.tsv`: by direction and length, by thickness and
   length, or by width and height, depending on the kind of stroke. Each class gets stroke parts of its own, fitted with
   the same code and the same limit.
6. **`tools/refit.py`** fits all parts again, for shorter references. In `VARC`, a reference names the axes that it
   sets, so an axis left at zero takes no space. For every use of a part, `tools/coder.cc` looks for the reference that
   takes the fewest bytes and still keeps every point within the limit, and the part is trained to make these references
   short. A part is split in two where that saves bytes.
7. **`tools/assign.py`** decides which part draws what. A reference may take any part with the same structure, so
   similar parts merge, and parts that don't pay for themselves are dropped. Two straight bars of a glyph become one
   reference where that saves bytes. The script then picks the lists of axes that references can name, 128 with an index
   of one byte and 2,000 with two, trains the parts once more with the exact price of every reference, and assigns them
   again. In the end, a reference to a part takes 15.8 bytes on average in Sans and 15.0 in Serif.
8. **`tools/build.py`** writes the font. The deformations become 16 hidden axes, `C000` to `C015`, which all parts
   share. The parts become glyphs without a character. They are ordinary variable glyphs, stored in `CFF2` in the OTF,
   and as cubic and quadratic curves in `GLYF` and `GVAR` in the TTF. The contours that no part covers, 1.6% in Sans and
   1.7% in Serif, become such glyphs too, so a glyph made of parts never has an outline of its own.
9. **`tools/layout.py`** sets the order of the glyphs and rebuilds `GSUB` and `GPOS` for it. The glyphs made of parts
   come last, except for a few simple kanji, so `CharStrings`, `LOCA` and `GVAR` end before them: in the OTFs,
   `CharStrings` has entries for only 16,658 of the 76,249 glyphs in Sans and 20,108 of 79,575 in Serif. The Hangul
   syllables stand before the kanji, so the list of advances in `HMTX` can end after them. The kanji that no layout
   table mentions stand at the very end, and only they get IDs beyond 64k, so `GSUB` and `GPOS` stay 16-bit. Within each
   of these three groups, the glyphs follow the order of their characters, which keeps `cmap` small.
10. **The checks** compare both files with the original OTF through HarfBuzz: `tools/compare.cc` compares every contour,
    the advances and the vertical origins, and `tools/shape.cc` compares character mapping and about 3.5 million shaping
    results in five languages. `compare` then checks that FreeType and skrifa draw the new fonts as HarfBuzz does. Any
    difference above the limit fails the build. `package.sh` also runs `tools/bounds.py`, which checks the bounding
    boxes and side bearings of the TTFs.

## `CFF2` or `GLYF`

A part has up to 16 axes, each in two directions, alone and combined with the weight. Parts with axes have 35 variation
regions on average in Sans and 37 in Serif. The parts that are used most have more, so a part drawn for a glyph has
about 56. The glyph sets only some of the axes, on average 7.4 per part in Sans and 6.8 in Serif.

- In `CFF2`, a glyph lists the deltas of all regions before each `blend` operator, so a renderer has to read them all,
  even those multiplied by zero. Drawing all Sans glyphs means reading 549 million numbers, against 22 million in the
  original; about 70% of them have no effect.
- In `GVAR`, each region's deltas are a separate block with a known size, so a renderer skips the ones it doesn't need.
- `CFF2` is smaller, by 1.5 MB for Sans and 0.8 MB for Serif: each region costs 4 bytes per glyph in `GVAR`, points
  take a flag byte in `GLYF`, and there are two offset tables instead of one.

Other findings:

- `GLYF` can mix cubic and quadratic curves. `tools/quad.py` replaces a cubic by one quadratic wherever all uses stay
  within the limits: 2 units, or 1 for outlines that are not split into parts. It fits the control point to the error
  that is left in each use. This saves 0.4% for Sans and 2.9% for Serif, at the same speed. In the parts, 11% and 31% of
  the cubics qualify. Limits of 2.5 or 3 units would drop only 1–4% more of the parts' data.
- Tighter region lists would not help `CFF2` much. Each part already lists only the regions it uses. Of its deltas, 15%
  (Sans) and 28% (Serif) are zero, but one list per contour would save less than 0.2% of them, because nearly every
  region moves every contour, and the lists would take more bytes than that. Even one list per number would save only
  0.1 and 0.5 MB, counting 3 bytes to select each list but not the lists themselves, and 16% and 28% of the numbers
  read. The rest of the waste is in axes that a glyph leaves at zero, which only skipping can avoid.
- Leaving out `GVAR` deltas that can be interpolated from their neighbours saves 2.7% for Sans and 0.6% for Serif (1.7%
  and nothing in WOFF2), but makes drawing 17–36% slower. The fonts contain all deltas; `iup` as an argument of
  `tools/build.py` makes the smaller version.
- fontTools' `OPTIMIZE_FONT_SPEED` makes the OTFs 2% larger and changes the drawing time by at most 1.3%. It is off.
- Chinese regional forms take two steps in `GSUB`. China, Taiwan and Hong Kong share lookups from the Japanese glyph to
  a regional form, and each has a lookup of its own for its exceptions. With the glyphs of the two steps next to each
  other, `GSUB` and `GPOS` together take less than half the space they take in the original. Text in Chinese and Korean
  takes a little longer to shape ([details](#speed)).
- The TTFs keep `VORG`, which HarfBuzz and skrifa use for TrueType outlines too.

## Speed

Time to draw every glyph once at weight 400, without rasterizing, in milliseconds on one core of a Ryzen 9 5900X:

| | | Original OTF | VARClaudia OTF | | Original TTF | VARClaudia TTF | |
|---|---|---:|---:|---:|---:|---:|---:|
| Sans | HarfBuzz | 97 | 938 | 9.7× | 71 | 463 | 6.5× |
| | FreeType | 263 | 1,578 | 6.0× | 130 | 669 | 5.2× |
| | skrifa | 156 | 1,336 | 8.6× | 106 | 641 | 6.1× |
| Serif | HarfBuzz | 182 | 1,427 | 7.8× | 108 | 628 | 5.8× |
| | FreeType | 397 | 2,301 | 5.8× | 196 | 903 | 4.6× |
| | skrifa | 291 | 2,027 | 7.0× | 162 | 876 | 5.4× |

These are medians of seven runs of HarfBuzz's `hb-draw-all`, made with `tools/bench.py`, with the
[changes below](#changes-in-the-renderers) in all three renderers. The VARClaudia fonts have 10,714 (Sans) and 14,040
(Serif) glyphs more, the parts and the contours outside them, which are also drawn. The original TTFs have quadratic
curves.

Drawing is slower because a kanji is put together from 9 or 11 parts on average, and each part is interpolated along
axes of its own.

Shaping 2,000 different kanji with `hb-shape` takes 57 (Sans) and 70 (Serif) nanoseconds per character in Japanese,
against 80 and 83 in the original OTFs. In Chinese it takes 158 to 197, against 135 to 142: regional forms go through
three or four lookups instead of two. In Korean it takes 123 and 137, against 115 and 122: there are still two lookups,
but with more subtables. That makes at most 0.12 ms more for the 2,000 characters.

Rasterizing takes 3 to 14% longer than for the original.
FreeType, average microseconds per glyph of the original, unhinted, at weight 400 (medians of three runs of `ftbench`,
without the time for the hidden glyphs):

| | Load | Render 16 px | 32 px | 64 px | 128 px |
|---|---:|---:|---:|---:|---:|
| Sans, original OTF | 3.5 | 3.7 | 5.8 | 9.7 | 16.4 |
| Sans, original TTF | 1.4 | 3.7 | 5.8 | 9.5 | 15.9 |
| Sans, VARClaudia OTF | 23.2 | 4.1 | 6.5 | 11.0 | 18.6 |
| Sans, VARClaudia TTF | 9.6 | 3.9 | 6.2 | 10.4 | 18.0 |
| Serif, original OTF | 5.4 | 4.8 | 7.9 | 13.4 | 23.2 |
| Serif, original TTF | 2.0 | 4.9 | 7.9 | 13.7 | 23.2 |
| Serif, VARClaudia OTF | 34.1 | 5.3 | 8.3 | 14.4 | 25.3 |
| Serif, VARClaudia TTF | 12.8 | 5.1 | 8.3 | 14.1 | 25.1 |

Decoding a whole WOFF2 file with Google's `woff2` library (`tools/unwoff.cc`), and the same per glyph of the
original:

| | Original OTF | VARClaudia OTF | Original TTF | VARClaudia TTF |
|---|---:|---:|---:|---:|
| Sans | 112 ms, 1.71 µs | 62 ms, 0.94 µs | 177 ms, 2.70 µs | 67 ms, 1.02 µs |
| Serif | 192 ms, 2.93 µs | 82 ms, 1.25 µs | 295 ms, 4.50 µs | 87 ms, 1.33 µs |

So with FreeType, the time saved in decoding the TTF pays for the slower loading of the first 13,400 (Sans) or
19,200 (Serif) different glyphs.

## Changes in the renderers

This work led to the following changes. The speeds and checks in this document are with all of them, except for the test
in Chromium.

| | | |
|---|---|---|
| HarfBuzz | [7072](https://github.com/harfbuzz/harfbuzz/pull/7072) | reads runs of numbers in a `CFF2` charstring at once, and skips the regions that a glyph leaves at zero |
| | [7074](https://github.com/harfbuzz/harfbuzz/pull/7074) | rules out such regions faster in `GVAR` |
| | [7080](https://github.com/harfbuzz/harfbuzz/pull/7080) | lets `LOCA` and `GVAR` end before the last glyph, when subsetting too |
| FreeType | [499](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/499) | the same two changes for `CFF2` as in HarfBuzz |
| | [500](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/500), [503](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/503) | faster `GVAR` deltas, and less recalculation for the widths of the parts |
| | [505](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/505) | lets `LOCA` end before the last glyph; without it, the TTFs lose nearly all glyphs made of parts |
| | [504](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/504) | sets the vertical bearings of glyphs built by `VARC`, and corrects their widths if these vary |
| | [497](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/497) | prefers `HMTX` and `VMTX` to `hmtx` and `vmtx` in fonts without `GLYF` too, if a font has both |
| | [498](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/498) | supports `FDSelect` format 4, for `CFF2` fonts with more than 65,535 charstrings and several font dictionaries |
| | [501](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/501), [502](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/502) | fix two bugs in loading version 2 of `avar` |
| skrifa | [2598](https://github.com/googlefonts/fontations/pull/2598), [2600](https://github.com/googlefonts/fontations/pull/2600) | the same two changes for `CFF2` as in HarfBuzz |
| | [2601](https://github.com/googlefonts/fontations/pull/2601) | faster `GVAR` deltas |
| | [2599](https://github.com/googlefonts/fontations/pull/2599) | keeps the fractions of interpolated `CFF2` coordinates, as FreeType does |
| | [2597](https://github.com/googlefonts/fontations/pull/2597) | gives glyphs without a charstring to the automatic hinter; without it, hinted text in the OTFs loses nearly all glyphs made of parts |
| | [2602](https://github.com/googlefonts/fontations/pull/2602) | treats glyphs past the end of `LOCA` as empty |
| fontTools | [4610](https://github.com/fonttools/fonttools/pull/4610) | reads `LOCA` and `GVAR` tables that end before the last glyph; without it, the TTFs can't be subset |
| OTS | [326](https://github.com/khaledhosny/ots/pull/326) | adds to the support for `VARC` and the 24-bit tables: `LOCA` and `GVAR` can end early, and fonts with `CFF2` keep `VORG` |

The changes for speed don't alter any outline. FreeType 497, 498, 501 and 502 make a difference only for other fonts.

ISO/IEC 14496-22:2026 allows `HMTX` and `VMTX` only next to `GLYF`. The OTFs use them with `CFF2`, as [proposed for the
standard](https://github.com/harfbuzz/boring-expansion-spec/issues/183). That `LOCA` and `GVAR` can end before the last
glyph is a [proposal](https://github.com/harfbuzz/boring-expansion-spec/pull/184), too.

## Building

You need Linux, Python 3 with NumPy and SciPy, GCC, a recent development version of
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
Fontations, and pass only with the changes above. Set `FREETYPE` to the folder of a `libfreetype` to use that one
instead of the installed one.

The fonts go to `fonts/` and intermediate files to `work/` (about 1.2 GB for both families); git ignores both. To start
from a later step, name it: `./build.sh Sans build` rebuilds the font from the saved fit. On a 12-core machine, a family
takes 26 to 27 minutes with all checks while other programs are running: `choose` 8 to 10, `assign` 5 to 7, `refit` 4 to
5 and `parse` 3 to 4. `JOBS` sets the number of worker processes for most steps.

`./proof.sh` renders the samples above (it also needs ImageMagick), and `./package.sh` repeats the checks and stages
the release files in `dist/` (it also needs the Python module `brotli`).

## Data

- `data/ids.txt`: character decompositions from the [CJKVI database](https://github.com/cjkvi/cjkvi-ids), which is
  based on the CHISE IDS database.
- `data/contour-orders-Sans.tsv`: the orders in which the strokes of the common parts are drawn. The same radical is
  often drawn in several orders, which the fitting matches up by itself. Generated by `tools/orders.py` for study; the
  build reads neither this table nor the notes.
- `data/contour-order-notes.tsv`: notes from looking at those orders by eye, including cases where `parse.py` splits
  a character wrongly. `orders.py` merges them into the table. So far these cover 144 rows, for the most common Sans
  parts; Serif has no table yet.
- `data/stroke-classes.tsv`: the classes into which `tools/strokes.py` sorts the single strokes, for both families.
  Written by hand after looking at the strokes that are left outside the parts.

## Status

- The goal was 40% of the original size, before WOFF2, and both families are below it. `VARC` is 63% of the Sans OTF.
- The parts are chosen before `refit.py` shortens the references, so against prices that are too high.
- The parts were chosen by their size in `CFF2`; choosing them separately for the TTF could make it smaller.

## Licenses

The scripts use the [MIT License](LICENSE). The fonts are derived from [Noto
CJK](https://github.com/notofonts/noto-cjk), © Adobe, and use the [SIL Open Font License 1.1](OFL.txt). `data/ids.txt`
comes from the CJKVI database, which takes it from the CHISE project, and is distributed under the GPL, version 2 or
later.