# Noto CJK VARClaudia

Compact versions of the variable [Noto Sans CJK and Noto Serif CJK](https://github.com/notofonts/noto-cjk)
fonts, built with the `VARC` (variable composites) table of ISO/IEC 14496-22:2026.

The original fonts store every kanji as a full outline. These store about 2,100 shared parts, mostly radicals
such as 氵 or 木, and describe each kanji as a few adjusted parts placed next to each other.

| | Original | VARClaudia | |
|---|---:|---:|---:|
| Noto Sans CJK JP (wght 100–900) | 30,766,960 bytes | 15,390,320 bytes | 50.0% |
| Noto Serif CJK JP (wght 200–900) | 55,409,748 bytes | 21,313,088 bytes | 38.5% |

Sizes are uncompressed.

**What stays the same:** the characters, variation sequences, widths, vertical origins, layout features and weight
range. Each font has the forms for Japan, Korea, China, Taiwan and Hong Kong, selected by the language of the text;
Japanese is the default.

**What changes:** no point of any outline moves by more than 2 units (of 1000 per em) at the weights tested. Glyph
IDs differ from the original.

![Noto Sans CJK JP VARClaudia at three weights](proofs/Sans.png)

![Noto Serif CJK JP VARClaudia at three weights](proofs/Serif.png)

## Using the fonts

The files are `NotoSansCJKjp-VARClaudia-VF.otf` and `NotoSerifCJKjp-VARClaudia-VF.otf`. Their family names are
“Noto Sans CJK JP VARClaudia” and “Noto Serif CJK JP VARClaudia”, so they can be installed next to the originals.

They need a renderer that supports `VARC` and fonts with more than 65,535 glyphs. There is no fallback for older
software: the fonts have `MAXP`, `HHEA`, `HMTX`, `VHEA` and `VMTX` but not their lower-case counterparts, and `cmap`
has no format 4 subtable.

| Renderer | Status |
|---|---|
| HarfBuzz 15.2 | every glyph checked at four weights |
| FreeType 2.15 (development version) | every glyph checked at two weights |
| Fontations | not tested yet |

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
   share; the parts are ordinary variable `CFF2` glyphs. It then renumbers the glyphs: special ones first, then
   the parts, so that references to them fit in two bytes, then kanji by character, which keeps `cmap` small. Only
   kanji that no layout table mentions get glyph IDs beyond 64k, so `GSUB` and `GPOS` stay 16-bit.
6. **The checks** compare the result with the original through HarfBuzz: `tools/compare.cc` compares every contour
   and all metrics, and `tools/shape.cc` compares character mapping and about 3.5 million shaping results in five
   languages. Any difference above the limit fails the build. `tools/ftcheck.cc` does the outline comparison through
   FreeType and is run by hand.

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
- A TrueType version with cubic curves in the `GLYF` table is planned.

## Licenses

The scripts use the [MIT License](LICENSE). The fonts are derived from [Noto CJK](https://github.com/notofonts/noto-cjk),
© Adobe, and use the [SIL Open Font License 1.1](OFL.txt). `data/ids.txt` comes from the CJKVI database and is
distributed under the GPLv2.
