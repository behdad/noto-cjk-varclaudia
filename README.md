# Noto CJK VARClaudia

Compact versions of the variable [Noto Sans CJK and Noto Serif CJK](https://github.com/notofonts/noto-cjk)
fonts, built with the `VARC` (variable composites) table of ISO/IEC 14496-22:2026.

The original fonts store every kanji as a full outline. These store shared parts, radicals such as 亻 or 口, pairs of
strokes and single strokes: 2,213 in Sans and 2,533 in Serif. Each kanji is described as adjusted parts placed next to
each other, on average 8.42 in Sans and 9.57 in Serif. What several kanji have in common is stored once.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="proofs/size-dark.svg">
  <img alt="Bar chart of the file sizes in the table below, of the original fonts and VARClaudia, uncompressed and as WOFF2" src="proofs/size.svg">
</picture>

| | Original | VARClaudia | | Original WOFF2 | VARClaudia WOFF2 | |
|---|---:|---:|---:|---:|---:|---:|
| Noto Sans CJK JP, OTF | 30,766,960 | 9,413,156 | 30.6% | 13,502,912 | 7,091,384 | 52.5% |
| Noto Sans CJK JP, TTF | 36,174,296 | 10,287,684 | 28.4% | 14,266,772 | 7,414,612 | 52.0% |
| Noto Serif CJK JP, OTF | 55,409,748 | 12,307,928 | 22.2% | 19,762,528 | 9,131,716 | 46.2% |
| Noto Serif CJK JP, TTF | 59,929,612 | 13,210,812 | 22.0% | 21,615,080 | 9,593,172 | 44.4% |

Sizes are in bytes. **The price is speed:** in [skrifa](https://github.com/googlefonts/fontations), which Chrome uses,
the OTFs take 5 to 6 times as long to draw as the original OTFs, and the TTFs 4 to 5 times as long as the original TTFs
([details](#speed)). All timings here are with the pull requests and merge requests listed [at the
end](#changes-in-the-renderers).

The OTF and the TTF are built from the same parts, within the same error limit. **The TTF is the better choice**,
because it draws 1.8 to 2.2 times as fast as the OTF.

**[Try them in the browser](https://behdad.github.io/noto-cjk-varclaudia/)** (needs a custom Chromium build, see below;
others show images) or [download the fonts](https://github.com/behdad/noto-cjk-varclaudia/releases/latest). [NEWS.md](NEWS.md)
lists what changed in each release.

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

At those weights, all three draw the same outlines to within 0.04 units. FreeType 2.15.0, the last release, is not
enough: in the TTFs it leaves nearly all glyphs made of parts empty, and in the OTFs it drops the fractions of
coordinates.

The fonts were also tested in a custom Chromium build with an earlier state of [this
change](https://chromium-review.googlesource.com/c/chromium/src/+/9046265) and of the patches it lists, and with the
current version of [OTS](https://github.com/khaledhosny/ots/pull/326), the sanitizer for web fonts. Stock browsers
reject them. In that build, without hinting, a page of 1,000 characters at weight 250 was compared with the same page in
the original font: at most 0.0008% of the pixels differ by more than half the range from white to black. The original
OTF and TTF differ from each other by up to 0.0006%. The original Sans TTF was moved by one pixel for this, because its
line metrics differ (see below). The WOFF2 files give the same pictures as the uncompressed fonts. Vertical text
and printing to PDF were checked by eye. OTS writes `LOCA` at full length, so Chromium's renderer never gets the short
one.

The fonts have no hinting of their own: no `CFF2` stem hints and no TrueType instructions. Where hinting is on, as it is
by default on Linux, skrifa draws `VARC` glyphs through its automatic hinter.

FreeType does not read `VORG`, so its vertical origins differ from the other two, for the original OTF as well.

The Sans fonts take their line metrics from the original OTF (ascender 1160, descender −288). The original Sans TTF has
1000 and −200 in `hhea`, so lines of text sit differently than with that file.

## The name

VARClaudia is `VARC` plus Claude: the fonts are the work of [Claude](https://www.anthropic.com/claude), Anthropic's AI
model. They revive the idea of [smarties](https://github.com/googlefonts/smarties), which works out shared, variable
parts from the finished outlines of a font. smarties did that for Hangul. For kanji it got stuck on compatibility: the
same radical is drawn with its strokes in a different order from one character to the next. Here the code matches
them up by position and shape. Claude looked at the glyphs to design that, and to sort the strokes that are left over
into classes, and shaped the conversion around these two fonts instead of keeping it general.

So the fonts are the deliverable, and the scripts are the scratchpad they were made on.

## How it works

A kanji is a list of parts, each with a position and with values for the axes that deform it:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="proofs/parts-dark.svg">
  <img alt="The kanji 江 in Sans and 好 in Serif, taken apart: each part as it is stored and as the kanji adjusts it, and all of them together" src="proofs/parts.svg">
</picture>

The same part takes a different shape in each kanji that uses it. The parts are chosen to save bytes, so many are not
what a reader would call a component:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="proofs/reuse-dark.svg">
  <img alt="One part of Sans in 見, 算, 顔, 頭, 想, 買 and 員, and one part of Serif in 月, 門, 前, 角, 姉, 用 and 期" src="proofs/reuse.svg">
</picture>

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
   contours, and drops parts that don't pay for themselves.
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
7. **`tools/assign.py`** decides which part draws what.
   - All parts compete for the contours of each glyph, and the glyph takes the cheapest set that draws it. Parts that
     don't pay for themselves are dropped: of the 1,259 parts with several contours, 862 (68%) remain in
     Sans, and of 1,542 in Serif, 749 (49%).
   - `tools/pairs.py` joins single strokes that stand next to each other two by two, where one reference to a part for
     both takes less than two references: in the end, 39% of the references in Sans and 43% in Serif draw two strokes,
     and 53% and 49% draw one.
   - The script picks the lists of axes that references can name, 128 with an index of one byte and 2,000 with two, and
     trains the parts once more with the exact price of every reference.
   - `tools/thin.py` takes out of each part what it can do without: a deformation, what bold adds to it, or, in `CFF2`,
     the movement of a point relative to the one before it.
8. **`tools/share.py`** looks for outlines that are left over and occur more than once, moved or a little different:
   whole symbols, jamo and enclosed characters, and what remains of kanji next to their parts. They become parts, too.
   Kana, Latin letters and common punctuation stay complete outlines, because they would take two to three times as long
   to draw.
9. **`tools/train.py`** trains all parts once more, this time with all their uses. In the trainings before, each use
   pulls the part towards the reference that it has, and soon no use finds a shorter one any more. Here, a use that
   just misses a shorter reference pulls the part towards that one, too. The errors count with their square at first,
   so that a part can change a lot, and with their eighth power in the end, which brings every point back within the
   limit. This is done six times, and in between each use moves to the part with the same strokes that has become the
   cheapest for it. `tools/train.cc` looks for the references. They become 8% shorter: in the end, a reference to a
   part takes 15.4 bytes on average in Sans and 15.8 in Serif.
10. **`tools/nest.py`** finds groups of references that several glyphs have in common, such as the left half of a
    kanji. A group becomes a hidden glyph, and the glyphs refer to it. Groups never contain other groups. The 11,685
    groups make the Sans OTF 7% smaller, and the 7,320 in Serif 3%.
11. **`tools/build.py`** writes the font. The deformations become 16 hidden axes, `C000` to `C015`, which all parts
    share. The parts become glyphs without a character. They are ordinary variable glyphs, stored in `CFF2` in the OTF,
    and as cubic and quadratic curves in `GLYF` and `GVAR` in the TTF. The contours that no part covers, 0.7% in Sans
    and 1.0% in Serif, become such glyphs too: 1,995 glyphs in Sans and 3,746 in Serif have parts and an outline of
    their own.
12. **`tools/layout.py`** sets the order of the glyphs and rebuilds `GSUB` and `GPOS` for it. The glyphs made of parts
    come last, except for a few simple kanji, so `CharStrings`, `LOCA` and `GVAR` end before them: in the OTFs,
    `CharStrings` has entries for only 8,184 of the 81,267 glyphs in Sans (10%) and 11,748 of 78,382 in Serif (15%). The
    Hangul syllables stand before the kanji, so the list of advances in `HMTX` can end after them. The groups that are
    used most follow, because a reference to a glyph ID below 64k is two bytes shorter. The kanji that no layout table
    mentions and the other groups stand at the very end, and only they get IDs beyond 64k, so `GSUB` and `GPOS` stay
    16-bit. Within each of these sets, the glyphs follow the order of their characters, which keeps `cmap` small.
13. **The checks** compare both files with the original OTF through HarfBuzz: `tools/compare.cc` compares every contour,
    the advances and the vertical origins, and `tools/shape.cc` compares character mapping and about 3.5 million shaping
    results in five languages. `compare` then checks that FreeType and skrifa draw the new fonts as HarfBuzz does. Any
    difference above the limit fails the build. `package.sh` also runs `tools/bounds.py`, which checks the bounding
    boxes and side bearings of the TTFs.

All these choices use real prices. A part or an outline counts with the average of its bytes in the OTF and in the TTF,
and a reference with its bytes in `VARC`. Drawing time has a price as well, measured in processor cycles in all three
renderers and both formats: a reference counts for 1.5 bytes more, and 1,000 numbers in `CFF2` for one.

## `CFF2` or `GLYF`

The TTFs draw about twice as fast, because a renderer can skip the deltas that a glyph doesn't need. The OTFs are 0.9 MB
smaller: the TTFs take 9% more in Sans and 7% more in Serif.

A part has up to 16 axes, each in two directions, alone and combined with the weight, and so it has deltas for many
variation regions. A glyph sets only some of the axes:

| Average | Sans | Serif |
|---|---:|---:|
| Regions of a part that has axes | 38 | 40 |
| Regions of a part drawn for a glyph (the parts used most have more) | 52 | 53 |
| Axes that the glyph sets for it | 7.3 | 7.6 |

- `CFF2` lists the deltas of all regions before each `blend` operator, so a renderer has to read them all, even those
  multiplied by zero. For all Sans glyphs, that is 519 million numbers, 24 times as many as the 22 million in the
  original. About 69% of them have no effect.
- `GVAR` stores the deltas of each region as a block with a known size, so a renderer skips the ones it doesn't need.
- The TTFs are larger because each region costs 4 bytes per glyph in `GVAR`, points take a flag byte in `GLYF`, and
  there are two offset tables instead of one.

### Choices for the OTFs

Each part lists only the regions it uses, and `tools/build.py` merges similar lists where that saves bytes. This also
keeps the variation store below 65,535 bytes. The standard allows larger ones, but older tools don't.

Shorter lists would not help much, although 13% of the deltas in Sans and 26% in Serif are zero:

- One list per contour would save less than 0.3% of the deltas, because nearly every region moves every contour. The
  lists would take more bytes than that.
- One list per number would save 14% and 27% of the numbers read, but hardly any bytes: the deltas would take 3% more in
  Sans and 1.5% less in Serif. This counts 3 bytes to select each list, but not the lists themselves.

The rest of the waste is in axes that a glyph leaves at zero, which only skipping can avoid.

fontTools' `OPTIMIZE_FONT_SPEED` is off. It makes the OTFs 4% larger and changes the drawing time by at most 1.0%.

### Choices for the TTFs

`GLYF` can mix cubic and quadratic curves. `tools/quad.py` replaces a cubic by one quadratic wherever all uses stay
within the limits: 2 units, or 1 for outlines that are not split into parts. It fits the control point to the error that
is left in each use. In the parts, 14% of the cubics qualify in Sans and 42% in Serif. This saves 0.3% and 1.4%, at the
same speed. Limits of 2.5 or 3 units would drop only 1–6% more of the parts' data.

The fonts contain all deltas of `GVAR`. Leaving out those that can be interpolated from their neighbours saves 1.7% in
Sans and 0.7% in Serif (1.1% and nothing in WOFF2), but makes drawing 31–54% slower. `iup` as an argument of
`tools/build.py` makes this smaller version.

## Regional forms and vertical text

Chinese regional forms take two steps in `GSUB`. China, Taiwan and Hong Kong share lookups from the Japanese glyph to a
regional form, and each has a lookup of its own for its exceptions. With the glyphs of the two steps next to each other,
`GSUB` and `GPOS` together take less than half the space they take in the original. Text in Chinese and Korean takes a
little longer to shape ([details](#speed)).

The TTFs keep `VORG`, although the standard says to ignore it for TrueType outlines. HarfBuzz, skrifa and Chromium use
it there, too. Chromium needs it to place kanji in vertical text, because `GLYF` has no bounding box for a glyph made of
parts.

## Speed

Time to draw every glyph of the original once at weight 400, without rasterizing, in milliseconds on one core of a Ryzen
9 5900X:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="proofs/speed-dark.svg">
  <img alt="Bar chart of the drawing times in the table below, of the original fonts and VARClaudia, in skrifa, HarfBuzz and FreeType" src="proofs/speed.svg">
</picture>

| | | Original OTF | VARClaudia OTF | | Original TTF | VARClaudia TTF | |
|---|---|---:|---:|---:|---:|---:|---:|
| Sans | skrifa | 159 | 914 | 5.8× | 104 | 509 | 4.9× |
| | HarfBuzz | 93 | 917 | 9.9× | 66 | 462 | 7.0× |
| | FreeType | 238 | 1,029 | 4.3× | 123 | 564 | 4.6× |
| Serif | skrifa | 296 | 1,353 | 4.6× | 157 | 696 | 4.4× |
| | HarfBuzz | 173 | 1,356 | 7.8× | 100 | 625 | 6.2× |
| | FreeType | 358 | 1,491 | 4.2× | 186 | 757 | 4.1× |

These are medians of five runs of `tools/bench.py`, which draws with HarfBuzz's draw functions through each renderer.
All three are development versions with the pull requests and merge requests listed [at the
end](#changes-in-the-renderers), for the original fonts too. The original TTFs have quadratic curves.

Drawing is slower because a kanji is put together from 8.42 or 9.57 parts on average, and each part is interpolated
along axes of its own.

Shaping 2,000 different kanji with `hb-shape`, in nanoseconds per character (OTFs):

| | Sans, original | VARClaudia | | Serif, original | VARClaudia | |
|---|---:|---:|---:|---:|---:|---:|
| Japanese | 77 | 48 | 62% | 82 | 52 | 63% |
| Chinese (China) | 132 | 155 | 117% | 137 | 162 | 118% |
| Chinese (Taiwan) | 137 | 193 | 141% | 138 | 205 | 149% |
| Chinese (Hong Kong) | 135 | 183 | 136% | 140 | 192 | 137% |
| Korean | 115 | 115 | 100% | 120 | 127 | 106% |

In Chinese, regional forms go through three or four lookups instead of two. In Korean there are still two lookups, but
with more subtables. That makes at most 0.13 ms more for the 2,000 characters.

Rasterizing takes 3 to 9% longer than for the original. FreeType, average microseconds per glyph of the original,
unhinted, at weight 400 (medians of three runs of `tools/raster.cc`):

| | Load | Render 16 px | 32 px | 64 px | 128 px |
|---|---:|---:|---:|---:|---:|
| Sans, original OTF | 3.4 | 2.9 | 5.1 | 8.9 | 15.6 |
| Sans, original TTF | 1.5 | 3.0 | 5.1 | 8.8 | 15.1 |
| Sans, VARClaudia OTF | 16.0 (4.8×) | 3.2 (+9%) | 5.4 (+6%) | 9.4 (+6%) | 16.5 (+6%) |
| Sans, VARClaudia TTF | 8.4 (5.8×) | 3.1 (+3%) | 5.3 (+3%) | 9.1 (+4%) | 15.9 (+5%) |
| Serif, original OTF | 5.2 | 4.2 | 7.2 | 12.8 | 22.7 |
| Serif, original TTF | 2.1 | 4.2 | 7.2 | 12.7 | 22.3 |
| Serif, VARClaudia OTF | 22.5 (4.4×) | 4.4 (+6%) | 7.5 (+5%) | 13.3 (+4%) | 23.8 (+5%) |
| Serif, VARClaudia TTF | 11.4 (5.4×) | 4.4 (+3%) | 7.5 (+5%) | 13.4 (+5%) | 23.8 (+7%) |

Decoding a whole WOFF2 file with Google's `woff2` library (`tools/unwoff.cc`), and the same per glyph of the
original:

| | Original OTF | VARClaudia OTF | | Original TTF | VARClaudia TTF | |
|---|---:|---:|---:|---:|---:|---:|
| Sans | 112 ms, 1.70 µs | 52 ms, 0.79 µs | 47% | 176 ms, 2.68 µs | 56 ms, 0.85 µs | 32% |
| Serif | 192 ms, 2.93 µs | 68 ms, 1.03 µs | 35% | 291 ms, 4.44 µs | 71 ms, 1.08 µs | 24% |

So in skrifa, the time saved in decoding the TTF pays for the slower drawing of the first 19,400 (Sans) or 26,800
(Serif) different glyphs.

The TTFs gain more than the OTFs because WOFF2 stores `glyf` in a form of its own, which has to be turned back into a
table; `GLYF` is stored as it is. In Sans, unpacking alone takes 107 ms for the original TTF and nearly all of the 56 ms
for VARClaudia. Chromium also checks the font. There, loading the WOFF2 from memory takes this long:

| | Original OTF | VARClaudia OTF | | Original TTF | VARClaudia TTF | |
|---|---:|---:|---:|---:|---:|---:|
| Sans | 193 ms | 75 ms | 39% | 321 ms | 83 ms | 26% |
| Serif | 289 ms | 97 ms | 33% | 500 ms | 106 ms | 21% |

## Changes in the renderers

This work led to the following changes. The speeds in this document are with all of them, except for HarfBuzz 7084 and
FreeType 512 and 513, which came later.

| | | |
|---|---|---|
| HarfBuzz | [7072](https://github.com/harfbuzz/harfbuzz/pull/7072) | reads runs of numbers in a `CFF2` charstring at once, and skips the regions that a glyph leaves at zero |
| | [7074](https://github.com/harfbuzz/harfbuzz/pull/7074) | rules out such regions faster in `GVAR` |
| | [7080](https://github.com/harfbuzz/harfbuzz/pull/7080) | lets `LOCA` and `GVAR` end before the last glyph, when subsetting too |
| | [7084](https://github.com/harfbuzz/harfbuzz/pull/7084) | keeps `CFF2` variation stores of more than 65,535 bytes whole when subsetting |
| FreeType | [499](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/499), [508](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/508), [509](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/509) | the same two changes for `CFF2` as in HarfBuzz, and visits only the axes that a region uses |
| | [506](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/506), [507](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/507), [511](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/511) | less work for each charstring, in all CFF fonts: no hint maps without hinting, line ends computed once, and no memory allocations |
| | [510](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/510) | loads each part of a glyph with less work, for example without its metrics |
| | [500](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/500), [503](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/503) | faster `GVAR` deltas, and less recalculation for the widths of the parts |
| | [505](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/505) | lets `LOCA` end before the last glyph; without it, the TTFs lose nearly all glyphs made of parts |
| | [504](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/504) | sets the vertical bearings of glyphs built by `VARC`, and corrects their widths if these vary |
| | [497](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/497) | prefers `HMTX` and `VMTX` to `hmtx` and `vmtx` in fonts without `GLYF` too, if a font has both |
| | [498](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/498) | supports `FDSelect` format 4, for `CFF2` fonts with more than 65,535 charstrings and several font dictionaries |
| | [501](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/501), [502](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/502) | fix two bugs in loading version 2 of `avar` |
| | [512](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/512), [513](https://gitlab.freedesktop.org/freetype/freetype/-/merge_requests/513) | fix two crashes when memory runs out while a font is set to a weight |
| skrifa | [2598](https://github.com/googlefonts/fontations/pull/2598), [2600](https://github.com/googlefonts/fontations/pull/2600), [2605](https://github.com/googlefonts/fontations/pull/2605) | the same two changes for `CFF2` as in HarfBuzz, and visits only the axes that a region uses |
| | [2606](https://github.com/googlefonts/fontations/pull/2606), [2607](https://github.com/googlefonts/fontations/pull/2607) | reads numbers of one byte in a `CFF2` charstring eight at a time, and multiplies whole-number deltas without rounding |
| | [2601](https://github.com/googlefonts/fontations/pull/2601), [2604](https://github.com/googlefonts/fontations/pull/2604) | faster `GVAR` deltas, and less work to rule out the regions that a glyph leaves at zero |
| | [2599](https://github.com/googlefonts/fontations/pull/2599) | keeps the fractions of interpolated `CFF2` coordinates, as FreeType does |
| | [2597](https://github.com/googlefonts/fontations/pull/2597) | gives glyphs without a charstring to the automatic hinter; without it, hinted text in the OTFs loses nearly all glyphs made of parts |
| | [2602](https://github.com/googlefonts/fontations/pull/2602) | treats glyphs past the end of `LOCA` as empty |
| fontTools | [4610](https://github.com/fonttools/fonttools/pull/4610) | reads `LOCA` and `GVAR` tables that end before the last glyph; without it, the TTFs can't be subset |
| OTS | [326](https://github.com/khaledhosny/ots/pull/326) | adds to the support for `VARC` and the 24-bit tables: `LOCA` and `GVAR` can end early, all fonts keep `VORG`, and `CFF2` variation stores can have more than 65,535 bytes |

The changes for speed don't alter any outline. HarfBuzz 7084 and FreeType 497, 498, 501 and 502 make a difference only
for other fonts.

ISO/IEC 14496-22:2026 allows `HMTX` and `VMTX` only next to `GLYF`. The OTFs use them with `CFF2`, as [proposed for the
standard](https://github.com/harfbuzz/boring-expansion-spec/issues/183). That `LOCA` and `GVAR` can end before the last
glyph is a [proposal](https://github.com/harfbuzz/boring-expansion-spec/pull/184), too.

## Building

You need Linux on a processor with AVX2, Python 3 with NumPy and SciPy, GCC, a recent development version of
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

The fonts go to `fonts/` and intermediate files to `work/` (about 1.4 GB for both families); git ignores both. To start
from a later step, name it: `./build.sh Sans build` rebuilds the font from the saved fit. On a Ryzen 9 5900X (12
cores), building both families at the same time, with 12 processes each, takes about 75 minutes for Sans and 95 for
Serif. About a third of that is `assign.py`, and a quarter each `choose.py` and `train.py`; writing and checking the
fonts takes about 2 minutes. `JOBS` sets the number of worker processes for most steps.

Builds are reproducible on the same machine: with the same versions of the compiler and the libraries, they give the
same fonts, byte for byte. The versions used for the current release are listed in its notes. On another machine, the
fonts may come out a little different, because of floating-point arithmetic. The C++ helpers are compiled for the
processor they run on, and the libraries behind NumPy and SciPy choose their code by processor, too, so sums can be
rounded differently in the last digits. That is enough to tip the choice between two parts that cost almost the same,
and with it the size of the fonts. Such fonts have to pass the same checks: no point is off by more than 2 units.

`./proof.sh` renders the samples and the pictures of parts above (it also needs ImageMagick), and `./package.sh`
repeats the checks and stages the release files in `dist/` (it also needs the Python module `brotli`).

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

- The goal was 40% of the original size, before WOFF2, and both families are below it. `VARC` is 73% of the Sans OTF.
- The parts that `assign.py` can choose from come from `choose.py`, which knows only an estimate of the final prices.
- More rounds of the last training would save little: the last two of the six together save less than 0.2% of what the
  parts and references cost.

## Licenses

The scripts use the [MIT License](LICENSE). The fonts are derived from [Noto
CJK](https://github.com/notofonts/noto-cjk), © Adobe, and use the [SIL Open Font License 1.1](OFL.txt). `data/ids.txt`
comes from the CJKVI database, which takes it from the CHISE project, and is distributed under the GPL, version 2 or
later.