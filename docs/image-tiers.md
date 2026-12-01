# Image tiers — master, cleaned, display

Contract for `4444J99/journal-handwritten-web` #25
([2026-10-27-image-upscaling-methods] 01 · Image processing and upscaling
options for page scans). Implemented by `tools/image_tiers.py`; verified by
`tools/check.py` on every push/PR.

## The three tiers

| Tier | Location | What it is | Rule |
|---|---|---|---|
| **Master** | `site/img/**` (in place; the `p/` tier holds the full page scans) | The scan as published; checksummed in `manifest/` (one shard per file, see `docs/manifest.md`) | Never written by the pipeline. The tool only reads it and refuses an output path equal to the master path. |
| **Cleaned** | `images/cleaned/<page>.jpg` | Deterministic cleanup of the master: deskew, lighting flattening (which also suppresses faint show-through), percentile contrast stretch, median denoise, unsharp mask | No AI, no invented pixels. Parameters + measurements recorded per page in `images-manifest.json`. Colour is kept (RGB) — the plan's cleanup list does not include desaturation, and least transformation is the most faithful choice. |
| **Display** | `images/display/<page>.jpg` | Cleaned tier + AI super-resolution (Real-ESRGAN / SwinIR), **display use only** | Must record its super-resolution model + version in the manifest. A display file with no recorded model is not a display tier. **Pending:** no SR model is provisioned in this environment, so no display files exist yet and every trial entry records `display.status: pending`. |

## Recipe schema (`images-manifest.json`)

One entry per trial page:

```json
{
  "master": "site/img/p/diary55a.jpg",
  "master_sha256": "<sha256 of the master>",
  "cleaned": "images/cleaned/diary55a.jpg",
  "cleaned_sha256": "<sha256 of the cleaned file>",
  "recipe": {
    "color_mode": "RGB",
    "deskew_deg": 0.0,
    "background": {"method": "percentile-90", "small_max_dim": 400, "filter_size": 15},
    "contrast": {"method": "percentile-stretch", "lo": 1, "hi": 99},
    "denoise": {"method": "median", "size": 3},
    "sharpen": {"method": "unsharp", "amount": 0.5, "sigma": 2.0},
    "jpeg_quality": 92,
    "sr": null,
    "measurements": {
      "before": {"mean": 220.8, "std": 62.7, "lap_var": 3566.8, "dark_frac": 0.151},
      "after": {"mean": 213.4, "std": 82.0, "lap_var": 5216.2, "dark_frac": 0.163},
      "deskew_deg": 0.0,
      "deskew_estimated_deg": 0.0,
      "contrast_percentiles": [12.0, 252.0],
      "background_mean": 248.0
    }
  },
  "display": {"status": "pending", "reason": "no super-resolution model provisioned ..."}
}
```

`measurements` are computed on the luminance channel at full resolution:
`mean` / `std` (brightness / contrast), `lap_var` (Laplacian variance —
sharpness), `dark_frac` (fraction of pixels below 128 — ink coverage).
`sr` is `null` in a cleaned recipe by construction; any entry claiming a
super-resolution model in `master` or `cleaned` fails `tools/check.py`.

## Determinism

Same master + same tool version produce byte-identical cleaned files
(verified 2026-11-24 by running the trial twice and comparing SHA-256).
Rebuilding a page is re-running `tools/image_tiers.py clean` with the
recorded recipe; a changed recipe is a new `tool_version`, not a silent edit.

## Rescan fork (author's decision)

Whether the notebook can be rescanned at 600 dpi or more is the author's
call. The pipeline accepts a new master drop without rework: the new master
is checksummed into its `manifest/` shard, the cleanup is re-run, and the recipe
records the new master hash. Nothing in the cleaned or display tier assumes
a particular master resolution.

## Trial pages

The trial (see `docs/image-tiers-trial.md`) uses the in-repo `site/img/p/`
pages — the pipeline's master tier is this repo's images. The exchange doc's
suggestion of sample pages "from the etceter4 repo" is not used: those
originals are not in this repo, and pulling them in would be a new master
drop, which belongs to the rescan fork above.

## Crop tier (JHW #48)

One 4:5 cover per page, `site/img/crop/<page>.jpg` (1080×1350), recorded in
`images-crops.json` (a separate manifest from this tier's, so the trial
entries keep their own verifier). `tools/check.py` verifies the crops
manifest with the standard library alone: every cover exists, matches its
recorded hash, and is 1080×1350; the recorded paper box and cover box are
sane normalized boxes, and the cover box lies inside the paper box.

The rule, generalized from `production/kit/kit.py` (`render_line` /
`render_page`): measure the paper box first (`paper_box`, two-pass
border-darkness; see `docs/scan-measurements.md` — black bars exist on
only diary25/diary25a, the other 121 pages are already tight to the paper),
then crop the opening block's `j.json` line-box union — padded (0.030,
0.020), clamped to the paper box — and contain it on a 1080×1350 paper
canvas, upper third. Pages with no line-box rows (23 of 123) fall back to
the whole paper box, contained and centered. The frame template's A3
treatment (`production/kit/templates/frame-4x5.html`) loads the real
pre-cropped cover instead of the CSS approximation. No carousel exists in
the site reader yet, so there is nothing in the reader to wire; the covers
are available under `site/img/crop/` and asserted by `check.py` for the
reader to use when the carousel lands.

```sh
python3 tools/image_tiers.py crop          # all 123 pages
python3 tools/image_tiers.py verify-crops  # same checks CI runs
python3 tools/check.py                     # full integrity check incl. crops
```

## Running it

```sh
python3 tools/image_tiers.py measure site/img/p/diary55a.jpg
python3 tools/image_tiers.py clean site/img/p/diary55a.jpg images/cleaned/diary55a.jpg
python3 tools/image_tiers.py trial            # the six trial pages
python3 tools/image_tiers.py verify-manifest  # same checks CI runs
python3 tools/image_tiers.py crop             # all 123 pages (JHW #48)
python3 tools/image_tiers.py verify-crops     # same checks CI runs
python3 tools/check.py                        # full integrity check incl. manifest
```

Requires Pillow, numpy, scipy (local tooling only). `tools/check.py`
verifies the manifest with the standard library alone, so CI needs no new
dependencies.

## Size tier (JHW #274)

Narrower copies of every page scan for slow phones, written by
`python3 tools/image_tiers.py sizes` and checked by `verify-sizes` and
`tools/check.py` (standard library only).

| Width | Location | Written when |
|---|---|---|
| 480 px | `site/img/p480/<page>.jpg` | the `p/` scan is wider than 480 px (every page today) |
| 800 px | `site/img/p800/<page>.jpg` | the `p/` scan is wider than 800 px (all but 3 pages) |

- Source: the `p/` scan, read only. Lanczos resize, aspect kept (height
  rounded), JPEG quality 78 with 4:2:0 chroma, which is what the `p/` scans
  measure (luminance quantization table `[0][0] == 7` on all 123), so a copy
  differs from its scan only in pixel count. Re-running gives byte-identical
  files.
- Rule shared by the tool (`SIZE_WIDTHS`), `tools/check.py` (`SIZE_WIDTHS`)
  and the reader (`SIZE_W` in `site/index.html`): a width exists for a page
  exactly when it is narrower than the scan. A copy is never as wide as or
  wider than its scan; the checker refuses one.
- `images-sizes.json` records per page the scan's hash and size and each
  copy's file, hash and size. A changed scan fails the check until `sizes`
  is re-run.
- Use: the reader's book, study and revision views offer the copies and the
  scan through `srcset` with the drawn width in `sizes`, so the browser takes
  the smallest file that still covers the drawn size in device pixels. The
  canvas's 800 px-high page sprite is cut from a copy only when the copy's
  crop is itself at least 800 px high. No scan is shown above true size.
- Public builds: `tools/build_public.py` copies a released page's size
  copies with its `p/`, `i/` and `m/` files (`page_image_subdirs`); the
  release packet's whitelist and `post_poem.py`'s "every image the data asks
  for" check list them the same way. The WebP tier (`tools/scan_tier.py`,
  #29) re-encodes them like any other JPEG at the same pixel size, and the
  reader passes every `srcset` URL through `scanURL`, so the width
  descriptors still hold. The copies live in `img/p480/` and `img/p800/`,
  apart from the WebP tier's `img/w/`.
  Measurements: [`performance.md`](performance.md).
