# Sharpness option samples

Technical document. It contains no editorial content.

Open decision 10 in the 2026-11-29 record (issue #207) is the author's: "Sharpness approach: never
above true size, trace ink to outlines, or enlarge only for deliberately blurred backdrops." The
author also asked for "High quality, no pixelation" and to be shown options before anything is
fixed. `tools/sharpness_options.py` renders the three approaches for one page, at the same
sizes and for the same subjects, and writes one page (`index.html`) that shows them side by side
with their pixel dimensions. Nothing is marked chosen. The sheet carries measurements only.

```
python3 tools/sharpness_options.py diary1 --out OUTSIDE_REPO/sharpness/vf-0001 [--source SCAN]
```

`--out` must be outside the repository: rendered media is never committed. Exit 64 means refused.

## Source

The default source is the preserved full-resolution page crop `production/assets/<page>.jpg`
(1390 x 1959 for diary1, the page's true size), or the reader's full tier `site/img/p/<page>.jpg`
when no preserved crop exists. Subjects are cut with the page's recorded line geometry, which is
in page fractions, so the tool refuses a source whose aspect differs from the reader's scan by
more than 0.5%.

## What it renders

Every sample uses treatment 9's frame: the subject's own backdrop (inverted, dimmed, blurred,
`facsimile_post.BACKDROP_*`), with the subject centred on top over the red offset shadow.

| Approach | Subject | Backdrop |
|---|---|---|
| a, true size | scaled to fit its box, never above 1.0 | scaled to cover the frame, never above 1.0; a smaller backdrop sits centred on black |
| b, traced | the vector outline drawn at the scale that fits its box (no upper bound) | the vector outline drawn at the covering scale, then blurred |
| c, backdrop only | as a | the scan scaled to cover the frame at any scale, then blurred |

| Frame | Size | Subject box |
|---|---|---|
| square | 1080 x 1080 | 900 x 900 (the facsimile slide, `facsimile_post.W` and `MARGIN`) |
| reader | 1135 x 1600 | 1135 x 1600 (the reader's full page tier) |

Subjects: `page`; `stanza1` (union of the first block's line boxes, padded 0.025 x 0.018 as the
kit's detail render); `line1` (the first line box, padded 0.030 x 0.020 as the kit's line render).
Labels are positions, never text.

Output folder:

| Path | Content |
|---|---|
| `index.html` | the sheet: rules, trace measurements, and per frame and subject the three samples, each with frame, subject and source pixel sizes and both scales; under each sample its centre at one image pixel per CSS pixel |
| `a/`, `b/`, `c/` | `<frame>-<subject>.png` per approach (PNG, so compression adds nothing) |
| `trace/<subject>.svg` | the vector outline of each subject, source-pixel coordinates |
| `manifest.json` | every sample's measurements, trace measurements, settings, the source's and the canonical source's sha256, and the sha256 of every file |

## Tracing method

Deterministic, Pillow and NumPy only (no potrace or other tracer is installed):

1. Ink is luminance below the whole page's Otsu threshold (175 on diary1). The facsimile tools'
   fixed 120 leaves the centres of pale strokes open, which the trace would keep as holes.
2. Marching squares on the ink mask at the 0.5 level, pixel centres as samples. In the two saddle
   cases ink is joined across the diagonal (8-connected ink).
3. Douglas-Peucker simplification at 0.5 px on each closed contour; contours enclosing less than
   3 square pixels are dropped (specks and pinholes).
4. Each contour becomes a closed quadratic B-spline: its simplified points are the control points
   and the curve passes through the midpoints of its edges.
5. The SVG is one path with `fill-rule="evenodd"`. The PNG samples flatten every curve to segments
   of at most 1 px at the drawn scale, fill each contour into a 4x supersampled mask, combine the
   contours even-odd (XOR) and average 4 x 4 down.
6. Paper and ink colours are the per-channel medians of the non-ink and ink pixels of the subject.

"Ink agreement at 1.0" on the sheet is the intersection over union of the outline drawn at
1.0 with the ink mask it was traced from.

## diary1 measurements (2026-12-01)

| Frame, subject | Source px | a subject (scale) | b subject (scale) | c subject (scale) | a / b / c backdrop scale |
|---|---|---|---|---|---|
| square, page | 1390 x 1959 | 639 x 900 (0.4594) | 639 x 900 (0.4594) | 639 x 900 (0.4594) | 0.7770 / 0.7770 / 0.7770 |
| reader, page | 1390 x 1959 | 1135 x 1600 (0.8165) | 1135 x 1600 (0.8165) | 1135 x 1600 (0.8165) | 0.8167 / 0.8167 / 0.8167 |
| square, stanza1 | 843 x 286 | 843 x 286 (1.0) | 900 x 305 (1.0676) | 843 x 286 (1.0) | 1.0 / 3.7762 / 3.7762 |
| reader, stanza1 | 843 x 286 | 843 x 286 (1.0) | 1135 x 385 (1.3464) | 843 x 286 (1.0) | 1.0 / 5.5944 / 5.5944 |
| square, line1 | 482 x 131 | 482 x 131 (1.0) | 900 x 245 (1.8672) | 482 x 131 (1.0) | 1.0 / 8.2443 / 8.2443 |
| reader, line1 | 482 x 131 | 482 x 131 (1.0) | 1135 x 308 (2.3548) | 482 x 131 (1.0) | 1.0 / 12.2137 / 12.2137 |

| Trace | Contours | Points | Dropped | Ink agreement at 1.0 | SVG bytes |
|---|---|---|---|---|---|
| page | 285 | 20961 | 107 | 0.9643 | 619371 |
| stanza1 | 33 | 2009 | 7 | 0.9625 | 55023 |
| line1 | 16 | 611 | 3 | 0.9611 | 16176 |

At both frames the whole page is reduced by all three approaches; the approaches differ only for
subjects smaller than their box. In approach b the backdrop is the vector drawn at the covering
scale, so no raster is enlarged in b.

## Checks

`tests/test_sharpness_options.py`: the size rules for every approach and frame (a never above 1.0
in either layer; b drawn at the fitting scale; c's subject as a and its backdrop at the covering
scale), marching squares on known shapes (square, both saddles), holes kept by even-odd fill,
specks dropped, measured colours, Douglas-Peucker on a square, Otsu on two levels, the diary1 build
(source, frame sizes, manifest hashes, pixel dimensions on the sheet, no line of the poem in any
text file, trace agreement above 0.9), byte-identical output, and the refusals. Two full diary1
runs on 2026-12-01 were byte-identical (`diff -r`). The sheet was opened in Chromium at 1100 px and
390 px wide (no horizontal page scroll), and the stanza SVG renders with its holes.
