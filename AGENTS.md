# Working on this repository

The fonts are the product; the scripts only have to build them. Read [README.md](README.md) first.

- **Documentation holds what is true now.** Record every finding about size, speed and formats in `README.md`, and
  replace numbers when they change. What changed, and what was tried before, goes into commit messages.
- **Add an entry to `NEWS.md` for every release**: what changed for those who use or build the fonts, and the new sizes.
- **Fonts are not committed.** They go into GitHub releases: `package.sh` checks everything and stages the files in
  `dist/`. The demo page is deployed from the latest release.
- **Check every change** with `./build.sh Sans build` and `./build.sh Serif build`. The limit is 2 units at the worst
  point, for every glyph. Metrics, `cmap` and shaping must match the original exactly.
- Backward compatibility is not a goal. Use the 24-bit tables of ISO/IEC 14496-22:2026 (`MAXP`, `HHEA`, `HMTX`, `GLYF`
  and so on) without their old counterparts, and no `cmap` format 4.
- One font per family has all regional forms, with Japanese as the default. Keep `VORG` in the TTFs as well.
- In `GLYF`, the bounding box is that of all points of the default master, control points included, and the left side
  bearing equals its xMin.
- Browsers pass web fonts through OTS, which can drop or rewrite tables. When the tables change, compare what OTS writes
  with the font, and look at horizontal and vertical text in Chromium.
- Measure speed with nothing else running, in HarfBuzz, FreeType and skrifa (`tools/bench.py`).
- The charts in `README.md` are drawn from its tables. When the numbers change, run `python3 tools/charts.py README.md
  proofs`.
