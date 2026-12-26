# Noto CJK VARClaudia

Compact versions of the variable [Noto Sans CJK and Noto Serif CJK](https://github.com/notofonts/noto-cjk)
fonts, built with the `VARC` (variable composites) table of ISO/IEC 14496-22:2026.

The original fonts store every kanji as a full outline. These store about 2,500 shared parts, radicals such
as 氵 or 木 and single strokes, and describe each kanji as a few adjusted parts placed next to each other.

| | Original | VARClaudia | | Original WOFF2 | VARClaudia WOFF2 | |
|---|---:|---:|---:|---:|---:|---:|
| Noto Sans CJK JP, OTF | 30,766,960 | 13,723,048 | 44.6% | 13,502,912 | 8,559,576 | 63.4% |
| Noto Sans CJK JP, TTF | 36,174,296 | 15,446,444 | 42.7% | 14,266,772 | 9,107,256 | 63.8% |
| Noto Serif CJK JP, OTF | 55,409,748 | 18,772,644 | 33.9% | 19,762,528 | 11,063,724 | 56.0% |
| Noto Serif CJK JP, TTF | 59,929,612 | 19,830,420 | 33.1% | 21,615,080 | 11,728,448 | 54.3% |

Sizes are in bytes. The OTF and the TTF have the same shapes; **the TTF is the better choice**, because it is
much [faster to draw](#speed).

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
| skrifa 0.50, used by Chrome | yes, but rounds coordinates down to whole units | yes |

The demo page was also tested in a custom Chromium build with
[CL 9046265](https://chromium-review.googlesource.com/c/chromium/src/+/9046265/1) and the patches it lists, with all four
WOFF2 files. Stock browsers reject the fonts. In that build, without hinting, a page of 1,000 characters at weight 250
was compared with the same page in the original font: at most 0.0006% of the pixels differ by more than half the range
from white to black. Between the original OTF and TTF it is 0.0003%.

The fonts have no hinting of their own: no `CFF2` stem hints and no TrueType instructions. Where hinting is on, as it is
by default on Linux, skrifa draws `VARC` glyphs through its automatic hinter. That needs
[fontations PR 2597](https://github.com/googlefonts/fontations/pull/2597): without it, the OTFs lose the kanji that have
no charstring, 2,503 in Sans and 2,839 in Serif. The TTFs are not affected.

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
   (Hangul syllables are split into their letters) and learns from the whole font what each part looks like and where
   it sits.
4. **`tools/choose.py`** (with `tools/fit.py`) builds a model for each part: an average shape plus up to 16 ways to
   deform it, found with a weighted SVD of all its occurrences. Light and bold are fitted together, so a kanji needs
   no variation data of its own. Fitting minimizes the *largest* error rather than the average one. Parts that would
   need more than 16 axes are split into pieces. For each glyph, the script then picks the cheapest combination of
   parts, single strokes and leftover original contours, and drops parts that don't pay for themselves. The prices
   are real bytes: those of a reference in `VARC` and of an outline in `CFF2`.
5. **`tools/strokes.py`** fits the single strokes a second time. `choose.py` needs a price for every contour before it
   picks the parts, so it fits its stroke parts per kind of contour, over the whole font. The strokes that end up
   outside the parts are a narrower set: dots, sweeps and bars of every direction and length. The script sorts them
   into classes with the hand-made table `data/stroke-classes.tsv`: sweeps and dots by direction and length, bars by
   thickness and length, corner shapes by the way they turn, boxes by width and height. Each class gets stroke parts
   of its own, fitted with the same code and the same limit. A reference to a single stroke then takes 18.0 bytes on
   average in Sans and 17.6 in Serif, and 1.1% and 1.4% of the contours keep an outline of their own.
6. **`tools/build.py`** writes the font. The deformations become 16 hidden axes, `C000` to `C015`, which all parts
   share; the parts are ordinary variable glyphs, stored in `CFF2` in the OTF, and as cubic and quadratic
   curves in `GLYF` and `GVAR` in the TTF. It then renumbers the glyphs: special ones first, then
   the parts, so that references to them fit in two bytes, then kanji by character, which keeps `cmap` small. Only
   kanji that no layout table mentions get glyph IDs beyond 64k, so `GSUB` and `GPOS` stay 16-bit.
7. **The checks** compare the result with the original through HarfBuzz: `tools/compare.cc` compares every contour
   and all metrics, and `tools/shape.cc` compares character mapping and about 3.5 million shaping results in five
   languages. `compare` then checks that FreeType and skrifa draw the new fonts as HarfBuzz does. Any difference above
   the limit fails the build. `tools/bounds.py` checks the bounding boxes and side bearings of the TTFs.

## `CFF2` or `GLYF`

A part has about 50 variation regions: up to 16 axes, each in two directions, alone and combined with the weight. A
kanji uses only some of them, on average 8 to 9 axes per part.

- In `CFF2`, a glyph lists the deltas of all regions before each `blend` operator, so a renderer has to read them all,
  even those multiplied by zero. Drawing all Sans glyphs means reading 546 million numbers, against 22 million in the
  original; about 63% of them have no effect.
- In `GVAR`, each region's deltas are a separate block with a known size, so a renderer skips the ones it doesn't need.
- `CFF2` is smaller, by 1.7 MB for Sans and 1.1 MB for Serif: each region costs 4 bytes per glyph in `GVAR`, points
  take a flag byte in `GLYF`, and there are two offset tables instead of one.

Other findings:

- `GLYF` can mix cubic and quadratic curves. `tools/quad.py` replaces a cubic by one quadratic wherever all uses stay
  within the limits: 2 units, or 1 for outlines that are not split into parts. It fits the control point to the error
  that is left in each use. This saves 0.4% for Sans and 3.0% for Serif, at the same speed. In the parts, 12% and 33% of
  the cubics qualify. Limits of 2.5 or 3 units would drop only 1–4% more of the parts' data.
- Tighter region lists would not help `CFF2` much. Each part already lists only the regions it uses. Of its deltas, 18%
  (Sans) and 34% (Serif) are zero, but one list per contour would save less than 1% of them, because nearly every region
  moves every contour. Even one list per number, without counting the lists, would save 0.1 and 0.6 MB, and 17% and 32%
  of the numbers read. The rest of the waste is in axes that a kanji leaves at zero, which only skipping can avoid.
- Leaving out `GVAR` deltas that can be interpolated from their neighbours saves 1–2% (at most 1.4% in WOFF2) but makes drawing 13–34% slower.
  The fonts contain all deltas; `iup` as an argument of `tools/build.py` makes the smaller version.
- fontTools' `OPTIMIZE_FONT_SPEED` does not make the OTF faster, and makes the Sans OTF 15% larger. It is off.
- The TTFs keep `VORG`, which HarfBuzz and skrifa use for TrueType outlines too.

## Speed

Time to draw every glyph once at weight 400, without rasterizing, in milliseconds on one core of a Ryzen 9 5900X:

| | | Original OTF | VARClaudia OTF | | Original TTF | VARClaudia TTF | |
|---|---|---:|---:|---:|---:|---:|---:|
| Sans | HarfBuzz | 91 | 970 | 10.7× | 71 | 655 | 9.3× |
| | FreeType | 321 | 2,775 | 8.6× | 148 | 1,137 | 7.7× |
| | skrifa | 177 | 3,260 | 18.4× | 118 | 923 | 7.8× |
| Serif | HarfBuzz | 166 | 1,380 | 8.3× | 105 | 846 | 8.1× |
| | FreeType | 497 | 4,183 | 8.4× | 226 | 1,485 | 6.6× |
| | skrifa | 332 | 5,149 | 15.5× | 178 | 1,178 | 6.6× |

These are medians of three runs of HarfBuzz's `hb-draw-all`, made with `tools/bench.py`. The VARClaudia fonts have about
2,100 glyphs more, the parts, which are also drawn. The original TTFs have quadratic curves.

The HarfBuzz rows need its development version: since [PR 7072](https://github.com/harfbuzz/harfbuzz/pull/7072) it reads
runs of numbers in a charstring at once and skips the regions that a glyph leaves at zero.

Rasterizing costs the same as for the original at small sizes, and up to 25% more at 128 pixels. FreeType, average
microseconds per glyph, unhinted, at weight 400 (`ftbench`):

| | Load | Render 16 px | 32 px | 64 px | 128 px |
|---|---:|---:|---:|---:|---:|
| Sans, original OTF | 4.4 | 3.9 | 6.3 | 10.4 | 17.7 |
| Sans, original TTF | 1.5 | 3.9 | 6.2 | 10.3 | 17.1 |
| Sans, VARClaudia OTF | 40.3 | 4.2 | 6.7 | 11.5 | 20.1 |
| Sans, VARClaudia TTF | 16.3 | 4.1 | 6.6 | 11.3 | 20.5 |
| Serif, original OTF | 6.7 | 5.2 | 8.4 | 14.5 | 25.0 |
| Serif, original TTF | 2.3 | 5.3 | 8.5 | 14.5 | 24.7 |
| Serif, VARClaudia OTF | 59.8 | 5.6 | 9.3 | 16.5 | 30.7 |
| Serif, VARClaudia TTF | 21.1 | 5.6 | 9.3 | 16.5 | 30.6 |

Decoding a whole WOFF2 file with Google's `woff2` library (`tools/unwoff.cc`), and the same per glyph in the font:

| | Original OTF | VARClaudia OTF | Original TTF | VARClaudia TTF |
|---|---:|---:|---:|---:|
| Sans | 115 ms, 1.75 µs | 75 ms, 1.11 µs | 176 ms, 2.69 µs | 81 ms, 1.20 µs |
| Serif | 193 ms, 2.94 µs | 99 ms, 1.47 µs | 295 ms, 4.50 µs | 104 ms, 1.54 µs |

So with FreeType, the time saved in decoding the TTF pays for the slower loading of the first 6,400 (Sans) or
10,100 (Serif) different glyphs.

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

The fonts go to `fonts/` and intermediate files to `work/` (about 750 MB); git ignores both. To start from a later
step, name it: `./build.sh Sans build` rebuilds the font from the saved fit. The `choose` step takes several
minutes on a 24-core machine; the others are much faster. `JOBS` sets the number of worker processes.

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
- `data/stroke-classes.tsv`: the classes into which `tools/strokes.py` sorts the single strokes, for both families.
  Written by hand after looking at the strokes that are left outside the parts.

## Status

- Sans is still short of the 40% size target. `VARC` is two thirds of the Sans OTF; 62% of its references are to
  single strokes, and 6,282 Sans glyphs still carry some outline of their own.
- The parts are chosen before the single strokes are fitted a second time, so against stroke prices that are too high.
- The parts were chosen by their size in `CFF2`; choosing them separately for the TTF could make it smaller.

## Licenses

The scripts use the [MIT License](LICENSE). The fonts are derived from [Noto CJK](https://github.com/notofonts/noto-cjk),
© Adobe, and use the [SIL Open Font License 1.1](OFL.txt). `data/ids.txt` comes from the CJKVI database and is
distributed under the GPLv2.
