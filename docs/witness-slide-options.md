# Photo witness as a second slide: option samples

Issue #451. `docs/decisions.md`, Left open 23, part 2: whether a photo witness becomes a second
slide where one exists. The post today is one image per page (#253). This tool renders that post and
the two-slide alternatives side by side so the author can rule. It chooses nothing, posts nothing,
writes nothing in the repository and changes nothing in `tools/facsimile_post.py`'s output.

```
python3 tools/witness_slide_options.py --page diary1 --photo PATH_OUTSIDE_REPO [--photo ...] \
    --out OUTSIDE_REPO/witness-options [--witness WIT_ID ...] [--date YYYY-MM-DD]
```

Pillow and the standard library only (with this repository's tools).

## The options

The order is not a ranking.

| Key | Slides | Parameters |
|---|---|---|
| `00` | 1 | the post as decided today: `facsimile_post.post_slide()`, byte for byte |
| `pN-after-whole` | 2 | slide 1 the page, slide 2 photo N fitted whole |
| `pN-before-whole` | 2 | slide 1 photo N fitted whole, slide 2 the page |
| `pN-after-region` | 2 | as `pN-after-whole`, photo N cropped to the page's region |
| `pN-before-region` | 2 | as `pN-before-whole`, photo N cropped to the page's region |

A photo slide is drawn by `facsimile_post.post_slide()` itself, so it has slide 1's look: 1080 x 1350,
flat mid grey `rgb(128,128,128)`, the soft shadow (`SHADOW_OFFSET`, `SHADOW_BLUR`, `SHADOW_OPACITY`),
the `POST_MARGIN`, and never above the photo's true size. A photo is turned upright by its Exif
orientation before it is drawn.

**Region.** The two region options are made only where `source/witnesses.json` gives a region for
the photo: pass `--witness WIT_ID` once per `--photo`, in the same order, naming a `kind: photo` record
linked to a piece on the page, with `region: {x, y, w, h}` as fractions of the upright photo. The
register's schema (`schemas/witness-record.schema.json`) has no `region` field today and the register
is empty, so with the committed register no region option is made; the sheet lists each one not made
and why. A `--witness` that is not in the register, not a photo, or linked to a piece on another page
is refused.

## What each option carries

- Its slides, `<key>/slide-N.jpg`.
- The alt-text lines it would need: the page's line from today's template
  (`facsimile_post.post_alt_lines`), and for the photo slide the same template with "Photo of" for
  "Scan of" (shortened the same way when it would pass 100 characters).
- `limits`: `facsimile_gate.check_limits` on its slides, with the page's caption and tags as built
  today. A carousel of two is within Instagram's limits.

`index.html` labels each option by its parameters only: slide count, which slide the photo is, the
fit, and the photo's pixel size as captured, upright, the part drawn and as shown. It carries no
recommendation, no preselection and no interpretive text. `manifest.json` has `"chosen": null`,
`"recommended": null` and `"chosen": false` on every option; it names no photo path or file name.

## Privacy

Every slide is a fresh baseline JPEG made from pixels: no Exif, XMP, GPS, ICC or IPTC segment of the
photo is written (whether device and place appear publicly is Left open 8). `--out` inside the
repository is refused, and named outright under `site/`, `studio/`, `studio-cf/`, `playground/` and
`release/posts/`; a `--photo` inside the repository is refused. The photos are never committed.

Exit codes: 0 written; 64 refused (no `--photo`, no `--out`, a refused `--out`, a photo or witness that
cannot be used). Without `--photo` it prints a usage line.

Tests: `tests/test_witness_slide_options.py` (a synthetic photo with Exif, GPS, XMP and ICC made in the
test). The Studio's Waiting tab lists Left open 23 with an **Open `tools/witness_slide_options.py`**
control (`tools/author_waiting.py`, `OPTION_SHEETS`).
