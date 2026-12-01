# Font fill-in sheet: from photographs to a test font

Issue #15 (2026-10-25: the author accepted the font fill-in sheet and its ingest, among six suggestions).
Tool: `tools/fillin_font.py`. Tests: `tests/test_fillin_font.py`. It replaces `ingest_fillin.py`, which
was written in the first build sessions and never reached this repository (see README, "Not in this
repository yet").

## The sheet

`claude/fillin_sheet.pdf` (Letter, two pages) repeats the handwriting font's weak characters:

| Page | Characters | Samples each |
|---|---|---|
| 1 | `X Q Z V K G J`, `0`–`9`, `! ? & ( ) ; : " ' - / ,` | 4 |
| 2 | `x z j q B C D E F H L M N P R S U W Y` | 3 |

Each cell has a grey label (top left), a dotted x-height line and a solid baseline. Each page has four
registration marks in the corners. The tool reads all of this geometry from the PDF itself
(`python3 tools/fillin_font.py layout`), so an A4 printing of the same sheet works the same way when
its PDF is given with `--sheet`.

## Filling it in (author)

1. Print at 100 % (no "fit to page"). Write one character per cell, sitting on the solid baseline; lower
   case reaches the dotted line. Keep inside the cell and below the label.
2. Photograph each page flat, upright, whole (all four corner marks visible), in even light, on a surface
   lighter or darker than the paper but not touching the marks. Export HEIC photos as JPEG.

## Building a test font

```
python3 tools/fillin_font.py ingest --photo page1.jpg --photo page2.jpg \
    --base site/fonts/handwriting.woff2 --out ~/fillin-trial-1
```

- One photograph per page; the page is recognised from which cell frames are printed. A single page is
  fine: the other page's characters are listed as without a sample.
- `--base` carries every glyph of that font over and puts the sheet's characters in place of the base
  glyphs for the same characters; its GSUB is kept, and the x-height comes from it. The base file is
  only read. Without `--base` the font holds the sheet's characters only, x-height 400 of 1000 units.
- `--pick X=2` uses the second X. Without a pick the first filled sample is used; the manifest marks
  each such glyph `first-filled (not an author choice)`. Which sample is right is the author's call.
- `--family NAME` names the test font (default `Fill-in Test`). The public font (`ajp-scribbles`,
  `site/fonts/handwriting.woff2`) is never written: replacing it is a separate, deliberate change.
- `--ink 0.6`: ink is anything darker than this fraction of the paper's brightness in its cell. Raise it
  for a light pen, lower it if grey guide lines show up in glyphs.

The output directory must not exist and may not lie under `site/`, `studio/`, `release/`, `releases/`,
`dist/` or `public/`. It receives:

| File | What |
|---|---|
| `<Family>-Regular.ttf` | the test font (TrueType) |
| `manifest.json` | sheet, photo and base-font SHA-256; marks found; every cell (filled or empty, ink area, whether ink touches the cell edge); every glyph (sample used, basis, advance, box) |
| `proof.png` | one row per character: each filled sample as photographed (the used one framed), then the new glyph |

The manifest names files only by hash. The outputs hold handwriting photographs' crops: keep them out of
this public repository.

## How it works

1. The four registration marks are found in the photo (a dark square ring around a dark centre, the one
   nearest each corner), then measured at full resolution.
2. A perspective transform from the four mark centres straightens the page onto the sheet's own point
   grid at `--dpi` (300).
3. Each cell is cut inside its frame and below its label; the ink threshold drops the grey guides.
4. The ink is traced along pixel edges (diagonal touches stay joined), specks are dropped, the outline is
   simplified (Douglas-Peucker) and smoothed into quadratic curves, keeping sharp corners.
5. The cell baseline becomes y = 0 and the dotted line the x-height; each glyph gets 50-unit side
   bearings.

## Limits

- Photographs must be upright; a page turned by 90° or more is not recognised.
- Spacing is a plain side bearing; no kerning is made. The base font's GPOS, if any, is not carried over.
- The proof is for choosing samples; it is not a quality judgement of the letters.
