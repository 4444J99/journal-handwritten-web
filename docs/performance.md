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

Bytes are wire bytes (the encoded length) of every request, whether it is
finished, failed part-way or still open when the count is taken. A finished
request counts its whole encoded length; an unfinished one counts the bytes it
had received so far. `bytesToReadable` takes that count when the scenario
becomes readable and `bytesTotal` once the network is quiet. `byKind` splits
the same `bytesTotal` by resource kind, so the kinds add up to the total.
Before #490 only finished requests were counted. The limits in
`tools/speed-budget.json` were checked against three runs under this
definition on 2026-12-02, and every byte value stayed within its limit.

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

## Service-worker updates

The rule: every release that changes a cached file bumps `CACHE_VERSION` in `site/sw.js`.
The new worker installs into a cache of the new name beside the old one. Install resolves (and therefore
`skipWaiting()` / `activate`) after the atomic core only; optional precache entries keep filling the new
cache in the background so a large optional list cannot delay deleting the old cache (#734 / #735).
On `activate` the worker deletes every cache whose name is not the current version, then
`clients.claim()`. An outgoing worker finishing an in-flight fetch will not recreate a cache
`activate` already deleted. The page shows no prompt, banner or text about an update; the
visitor's next navigation simply uses the new files, online (network-first) and offline (from the
new cache).

Checks: `tests/test_sw_cache.mjs` (the bump, the install beside the old cache, skipWaiting without
waiting for optional files, the deletion on activate, no update text) and `tests/sw-update.test.mjs`,
which runs `tools/verify_sw_update.mjs` in Chromium: install release A, serve release B (new cache
name, changed module), poll until only B remains with a settled registration, confirm the changed
module runs on the next navigation, online and offline. A mutation test confirms the check fails when
activate keeps the old cache.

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

## Speed budget (JHW #391)

The reader and the public site are held to a budget, checked by the local gate.

```
node tools/speed_budget.mjs [--budget FILE] [--json-out FILE] [--chrome PATH] [--python PATH] [--keep-build DIR]
python3 tools/ci_local.py --only speed-budget      # the same check, as the gate runs it
```

`tools/speed_budget.mjs` measures two targets with `tools/perf_reader.mjs` on
the slow-phone profile above, one cold run per scenario:

- **reader**: `site/` as it is in the repository;
- **public**: a public build made only for the measurement:
  `tools/build_public.py` into a temporary directory with a temporary
  release list naming the budget's pieces (`p001`). Nothing is written to the
  repository and `release/public.json` is neither read nor changed.

Every scenario (constellation, page-scan, page-words, page-study, on
`diary1`) is compared with its limits in `tools/speed-budget.json`:

| Metric | What it is |
|---|---|
| `firstPaintMs` | first contentful paint |
| `readableMs` | time until the scenario's page is readable (see "How it is measured") |
| `bytesToReadable`, `bytesTotal` | bytes over the wire until readable, and until the network is quiet |
| `requests` | completed requests |
| `largestImageBytes` | the largest image fetched |
| `cls` | cumulative layout shift |
| `failedRequests` | requests that failed: network failures and HTTP errors (a 404 or 500), not the browser's own `/favicon.ico` probe |
| `upscaledImages` | images drawn above their true size |

A value over its limit, or a scenario that never becomes readable, fails.
The tool exits 1 and prints the table with the offending rows marked `OVER`.
A malformed budget exits 2. In `tools/ci_local.py` this is the
`speed-budget` suite (`tests/speed-budget.test.mjs`, about 80 s). It is
skipped, with that reason in the receipt, when Chrome is not installed.
`tests/speed-budget-unit.test.mjs` (in `node-tests`) covers the budget
format, the comparison and the table without a browser.

**Setting the limits.** They are set by hand from a measured run and never
rewritten by the tool. The current ones come from 3 runs per target on
2026-12-01, on `main` at `662a768` (which added the cite layer of #394, two
more requests than the measurements below). They have headroom for a busy
machine:
- median times × 1.5;
- median bytes and largest image × 1.05;
- the most requests in any run + 2 (the constellation's count varies by one
  between runs);
- layout shift 0.01;
- failed requests at the most measured (0 for the reader, 7 or 8 for the
  public build, see below);
- no image above true size.

Reports:
[`performance/2026-12-01-391-budget-reader.json`](performance/2026-12-01-391-budget-reader.json),
[`performance/2026-12-01-391-budget-public.json`](performance/2026-12-01-391-budget-public.json). After an intended change, measure with
`node tools/perf_reader.mjs --runs 3` (add `--site DIR` for a public build)
and set the limits the same way. A limit raised to let a change through
needs saying so in its pull request.

Raised 2026-12-24 (#864): recording vf-0072 to vf-0074 (72 posted pages) adds their card
fields to `site/data/search.json`; only the reader `page-study` bytes to readable
crossed its limit (512 KB measured on the hosted runner, limit 512 KB). The limit
is 512 KB x1.05, rounded up to the next 32 KB: 544 KB.

Raised 2026-12-19: recording vf-0054 to vf-0056 (54 posted pages) adds their card
fields to `site/data/search.json`; only the reader `page-scan` bytes to readable
crossed its limit (506 KB measured on the hosted runner, limit 505 KB). The limit
is 506 KB x1.05, rounded up to the next 32 KB: 544 KB.

Raised 2026-12-14 (#827): recording 37 posted pages adds their card fields to
`site/data/search.json` (about +12 KB compressed), which the reader loads at
start, so it counts before every view is readable; only `page-words` crossed
its limit (`page-scan` and `page-study` stay inside). Measured 268 KB on the hosted runner; the limit is 268 KB x1.05,
rounded up to the next 32 KB: 288 KB.

Raised 2026-12-06 (#216): the public build ships `reader-coords.js`, which the
page views load to decide whether to show the Coordinates button (one more
request, about 14 KB compressed). Public `page-scan` bytes to readable and
bytes total and `page-words` bytes total were set to the median of 3 runs
× 1.05 from
[`performance/2026-12-06-216-public-coords.json`](performance/2026-12-06-216-public-coords.json);
the other limits were left as they were.

### Changes and measurements

Median of 3 runs each, `diary1`, device scale 3. Reports:
[`performance/2026-12-01-391-public-before.json`](performance/2026-12-01-391-public-before.json),
[`performance/2026-12-01-391-public-after.json`](performance/2026-12-01-391-public-after.json),
[`performance/2026-12-01-391-reader.json`](performance/2026-12-01-391-reader.json).

| Public build | First paint | Readable | Bytes to readable | Bytes total | Requests | Failed requests |
|---|---|---|---|---|---|---|
| constellation, before | 0.48 s | 1.94 s | 169 KB | 226 KB | 12 | 5 |
| constellation, after | **0.31 s** | 1.94 s | 168 KB | 226 KB | 12 | **4** |
| page-scan, before | 0.48 s | 2.46 s | 290 KB | 313 KB | 14 | 6 |
| page-scan, after | **0.29 s** | 2.52 s | 290 KB | 313 KB | 14 | **5** |
| page-words, before | 0.46 s | 1.56 s | 146 KB | 177 KB | 13 | 6 |
| page-words, after | **0.31 s** | 1.62 s | 145 KB | 177 KB | 13 | **5** |
| page-study, before | 0.48 s | 2.35 s | 268 KB | 291 KB | 15 | 6 |
| page-study, after | **0.32 s** | 2.33 s | 268 KB | 291 KB | 15 | **5** |

The readable times are the same before and after, within run-to-run
variation (about ±0.06 s). The failed-request column counts network failures
only, as the tool did when these were measured. It now also counts HTTP
errors, so the same "after" build shows 7 (constellation) or 8 failed
requests (see "Not changed"). The reader (`site/`) is unchanged by this
work:

| Reader | First paint | Readable | Bytes to readable | Bytes total | Requests | Largest image |
|---|---|---|---|---|---|---|
| constellation | 0.30 s | 11.07 s | 1,789 KB | 1,789 KB | 20 | `img/a/k0.jpg` 798 KB |
| page-scan | 0.30 s | 3.58 s | 474 KB | 2,019 KB | 24 | `img/a/k0.jpg` 798 KB |
| page-words | 0.30 s | 2.36 s | 245 KB | 1,823 KB | 23 | `img/a/k0.jpg` 798 KB |
| page-study | 0.31 s | 3.43 s | 437 KB | 1,982 KB | 25 | `img/a/k0.jpg` 798 KB |

What changed:

1. **The public page paints before its font arrives.** A public build
   renames the handwriting font and embeds it in `index.html` as about 40 KB
   of base64, so the page stays one standalone file (see `build_public.py`).
   That `@font-face` rule sat at the top of the page's first stylesheet,
   which has to be received and parsed before anything is painted.
   `build_public.defer_embedded_font_faces` moves the rule, unchanged, into
   its own `<style>` after the styles and markup and before the first
   `<script>`. The page paints first, and the reader's
   `document.fonts.load()` at boot still finds the face. First paint went
   from 0.46–0.48 s to 0.29–0.32 s, the same as `site/`.
2. **No preload of a font file the build does not ship.** `site/index.html`
   preloads `fonts/handwriting.woff2`. The public build embeds the font and
   does not copy that file, so the kept preload was a failed request on
   every first load. `build_public.drop_font_preloads` removes the preload
   of each font it re-embeds.
3. **The measuring tool.** `perf_reader.mjs` waited for every request to
   finish, but the reader's worker scripts are `blob:` URLs that never report
   finished. Each scenario therefore ran to its 90 s timeout (6 minutes for
   the four). `blob:` and `data:` URLs are now ignored (they never touch the
   network), and the four scenarios take about 55 s. The tool also
   - reports first paint;
   - finds a page's scan by its box (`.leaf[data-pid]`) rather than by file
     name, because a public build serves `img/w/<hash>.webp`;
   - recognizes the public font's name, `ajp-scribbles`;
   - finds the Chromium the browser tests use;
   - exports `measureSite()` for the budget.

Not changed, and why:

- **The constellation's line atlases** (`site/img/a/k0.jpg`, `k1.jpg`,
  1.6 MB): unchanged, as recorded above. A smaller first atlas changes what
  the first frame shows, which is the author's call.
- **The public font as a separate file.** Serving the renamed font as a
  hashed `fonts/<hash>.woff2` file would take about 32 KB (compressed) off
  the public `index.html`, which is 135 KB against `site/`'s 103 KB. It would
  undo the standalone-page decision recorded in `build_public.py`, and it
  touches the publish path (`post_poem.py` and its font checks). Left for a
  decision; with change 1 the embedded font no longer delays the first
  paint.
- **Reader modules and data files missing from a public build.**
  `notes-layer.mjs`, `witnesses-layer.mjs`, `dates-layer.mjs`,
  `read-progress.mjs` and `reader-coords.js` (modules), and
  `data/pools.json`, `data/redirects.json` and `data/translations.json`
  (data), are requested by the reader and not written into a public build.
  They are the 7–8 failed requests per scenario, and the reader runs without
  them. Whether the public site should carry those layers is a content
  decision, not a speed one; `pools.json` in particular holds the private
  sorting. So the budget holds their count where it is: a new failed request
  fails the gate.

### Runner baseline (JHW #551)

The `suites` workflow runs on `ubuntu-24.04` with Playwright 1.57's Chromium 143. On that runner (runs 47332716101
and 47350178954, 2026-12-04) the `page-study` scenario loads the same scan variant as `page-scan`, so it moves more
bytes than the 2026-12-01 local figures: reader 485 KB to readable, public 293-300 KB to readable and 332 KB in
total. Times were inside the budget (reader constellation 10.5 s, public scenarios under 2.5 s). The three byte
limits for `page-study` in `tools/speed-budget.json` were set to those measurements x1.05, rounded up to the next 32 KB.
When `node-tests` fails in CI, the workflow now prints the output of `tests/test_verify_site_v4.mjs`, and
`tools/ci_local.py` shows the first line of a multi-line TAP error, so the cause is in the log.

Serial execution was tested in suites job 145788818246, but did not resolve `node-tests`: 437 tests passed and the
desktop-light v4 verifier still reported `interaction check(s) failed: stack-reading`. That is an interaction-check
failure, not evidence of a missed animation frame, so runner CPU contention is not recorded as its cause. The
browser-specific `phone-viewports` and `speed-budget` jobs remain separate suites; the latter passed its runner test
in that workflow, although the job was red because the changelog check was stale.

The verifier now repeats the complete stack-reading interaction once when the first attempt fails. The desktop-light
cell is the browser's cold cell; this preserves a warm attempt while still failing a persistent interaction defect,
and reports both observations when the retry also fails. A regression test requires the failure-only retry. The hosted run on
the retry head (node-tests job 145865523347) failed with the same `desktop-light: interaction check(s) failed:
stack-reading`, so the retry did not fix it and the failure is not cold-start only. It is tracked in its own issue; this
change covers the speed-budget baseline and the diagnostics only.

## Repository weight budget (JHW #643)

`tools/size_budget.py` holds the repository's size, not the page's, against `tools/size-budget.json`; `tools/check.py`
runs it as `size-budget`. It uses `git ls-files` and file stats only.

- **Per-file cap:** 1 MiB (`cap_bytes`). A new tracked file above it fails. A file that must stay large is listed under
  `large` with a reason, and fails if it later grows past its listed bytes. Scans belong in the tiers
  (`docs/image-tiers.md`), not at full size.
- **Totals:** bytes under `site/`, `studio/`, `site/img/` and all tracked files, each allowed `headroom_pct` (5%) above the baseline.
- **Largest 20:** printed by `python3 tools/size_budget.py --report`, and stored in the baseline for reference.
- **Raising a cap or a total:** a reviewed change. Run `python3 tools/size_budget.py --write` (add `--reason "why"` when a new file
  above the cap is listed; it refuses without one), and commit `tools/size-budget.json` with the content. `--write` keeps existing
  reasons and drops files that are gone or back under the cap.

Tests: `tests/test_size_budget.py` (a temporary repository for pass, growth, new large file, listed exception, `--write`) and a test
that the committed baseline matches today's tree.
