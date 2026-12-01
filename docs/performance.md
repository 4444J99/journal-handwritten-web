# Reader performance on a slow phone (JHW #274)

How the reader (`site/index.html`) loads on a throttled mobile profile, what
was changed to reduce it, and the measurements before and after. Nothing on
screen changes; the reader fetches fewer bytes, fetches them in a better
order, and keeps its layout still.

## How it is measured

```
node tools/perf_reader.mjs [--runs 3] [--dpr 2] [--site DIR] [--page ID] [--scenario NAME]... \
                           [--json-out FILE] [--md-out FILE]
```

`tools/perf_reader.mjs` uses the repository's own test setup: the CDP client
(`tools/cdp_client.mjs`), the silent Chrome launch (`tools/silent_browser.cjs`)
and the headless Chrome the browser tests use (`CHROME_BIN`). It serves
`site/` the way a CDN would (gzip for text, `cache-control: no-store`), and
measures every scenario cold in a fresh browser context.

Profile ("slow phone"): 390x844 CSS px, device scale 3, touch; CPU slowed 4x;
150 ms round trip, 1.6 Mbit/s down, 750 kbit/s up (the figures Lighthouse
uses for its mobile run); browser cache disabled. The reader decodes scans
in a dedicated worker whose fetches travel on the worker's own DevTools
session, so the tool attaches every worker paused, throttles it the same way
and counts its bytes with the page's.

| Scenario | Opens | Readable when |
|---|---|---|
| constellation | `/` | `body.ready` (the canvas has its line atlases and has drawn) |
| page-scan | `#read-diary1` | the page's scan is decoded and on screen |
| page-words | `#words-diary1` | the transcription is in the document and the handwriting font is loaded |
| page-study | `#study-diary1` | the scan is decoded and on screen and the font is loaded |

Reported per scenario: time to first readable page; bytes over the wire until
readable and in total (until the network has been quiet for 2 s); requests;
the largest image; cumulative layout shift; the font's `font-display` and
when it finished loading; and every `<img>` drawn bigger in device pixels
than its file (read from a fresh `Image`, because an image chosen from
`srcset` reports a density-adjusted `naturalWidth`).

## Before and after

Median of 3 runs each, `diary1`, device scale 3. Before is `main` at
`9e468e9`; after is this change. Full reports:
[`performance/2026-12-01-before.json`](performance/2026-12-01-before.json),
[`performance/2026-12-01-after.json`](performance/2026-12-01-after.json).

| Scenario | Readable | Bytes to readable | Bytes total | Largest image | CLS | Font loaded |
|---|---|---|---|---|---|---|
| constellation, before | 10.96 s | 1,768 KB | 1,798 KB | `img/a/k0.jpg` 798 KB | 0.0003 | 0.75 s |
| constellation, after | 10.65 s | 1,769 KB | 1,799 KB | `img/a/k0.jpg` 798 KB | 0 | 0.65 s |
| page-scan, before | 4.40 s | 450 KB | 2,024 KB | `img/a/k0.jpg` 798 KB | 0.0003 | 0.74 s |
| page-scan, after | **3.40 s** | 451 KB | 2,026 KB | `img/a/k0.jpg` 798 KB | 0 | 0.66 s |
| page-words, before | 2.07 s | 223 KB | 1,828 KB | `img/a/k0.jpg` 798 KB | 0.0003 | 0.73 s |
| page-words, after | 2.08 s | 225 KB | 1,830 KB | `img/a/k0.jpg` 798 KB | 0 | 0.65 s |
| page-study, before | 5.42 s | 450 KB | 2,968 KB | `img/a/t1.jpg` 944 KB | 0.0003 | 0.73 s |
| page-study, after | **3.21 s** | **414 KB** | **1,989 KB** | `img/a/k0.jpg` 798 KB | 0 | 0.66 s |

Device scale 2 (a common cheaper phone), one run each:

| Scenario | Readable | Bytes to readable | Bytes total |
|---|---|---|---|
| page-scan, before | 4.37 s | 450 KB | 2,024 KB |
| page-scan, after | **3.11 s** | **377 KB** | **1,952 KB** |
| page-study, before | 5.36 s | 450 KB | 2,968 KB |
| page-study, after | **2.88 s** | **350 KB** | **1,924 KB** |

No run, before or after, drew an image above its true size, logged an
exception or had a failed request.

## What changed

1. **Responsive scan sizes** (`tools/image_tiers.py sizes`, see
   [`image-tiers.md`](image-tiers.md#size-tier-jhw-274)). Each `p/` scan
   has 480 px and 800 px copies (only widths narrower than the scan), at the
   scans' own JPEG settings. The book, study and revision views offer them
   through `srcset` with the drawn width in `sizes`, so the browser takes the
   smallest file that still covers the drawn size in device pixels; on a
   screen that needs the full scan it still gets the full scan. The canvas's
   800 px-high page sprite is cut from a copy only when that copy's crop is
   itself at least 800 px high, so the sprite has the same size as before. Public
   builds ship each released page's copies (see `image-tiers.md`). The
   reports in `performance/` were measured when the copies sat in
   `img/w480/` and `img/w800/`; they were renamed `img/p480/` and
   `img/p800/` afterwards, apart from the WebP tier's `img/w/` (#29), with
   identical bytes.
2. **Hidden canvas waits** for a page opened by link. The constellation
   behind a book page is not visible, but it used to fetch its two line
   atlases (1.6 MB) at the same moment as the page's scan. Now the atlases
   wait until the book's scans have arrived (at most 8 s), and closing the
   book releases them at once. This is most of the page-scan and page-study
   gain.
3. **Lazy thumbnails.** A thumbnail names its image in a `--tb` custom
   property and paints it only when it comes within 300 px of the screen
   (`IntersectionObserver`), so a closed page strip or a link list below
   the fold fetches nothing. A study view's link to another page of the same
   poem uses that page's own small scan (`img/m/`, about 30 KB) in the same
   box instead of a whole page atlas (about 1 MB).
4. **No layout shift.** Scan `<img>` elements carry `width` and `height`
   (the scan's size), so a view whose box is not already fixed (the
   revision view's scan) reserves it before the image arrives. Measured
   cumulative layout shift went from 0.0003 to 0 in every scenario.
5. **Font without blocking text.** The handwriting font is preloaded from
   the document head and declared `font-display: swap`. The reader already
   waits for the font before it draws any handwriting, so nothing renders
   in a fallback face; the font simply starts downloading about 90 ms
   earlier.

## What was not changed, and why

- **The constellation** is bound by its two line atlases (`img/a/k0.jpg`,
  `img/a/k1.jpg`, 1.6 MB of its 1.8 MB). The opening frame draws from them,
  so a smaller or progressive atlas would change what the first frame shows
  (or rewrite the published atlas files). Left as is; it is the next target
  if a lower-resolution first frame is ever acceptable.
- **The font is fetched twice** in these runs (61 KB "font" for a 30 KB
  file): the service worker caches it on install. The test server sends
  `no-store`; on the live host the second request is a revalidation of the
  first, not a second download.
- **Spreads** (`img/s/`), the revisions plate (`img/h/`) and the facsimile
  dialog's scan keep their single file: they are shown large or rarely.

## Checks

- `tests/reader-sizes.test.mjs` (live page, headless Chrome, device scale
  1, 2 and 3): `srcset` and size attributes on the scan, the chosen file
  covers the drawn size, a narrow screen gets a narrower copy, no atlas is
  requested before the page scan has arrived, the constellation becomes
  ready after the book closes, strip thumbnails fetch nothing while the
  strip is closed and paint once it opens, the font preload and `swap`.
- `tests/test_image_sizes.py`: the size-tier verifier (missing, extra,
  enlarged, mis-sized, moved, re-hashed copies; changed scans), the shared
  width list in the tool, checker and reader, determinism, and the real
  repository's tier.
- `tools/check.py` verifies `images-sizes.json` and lists every copy as a
  site reference.
