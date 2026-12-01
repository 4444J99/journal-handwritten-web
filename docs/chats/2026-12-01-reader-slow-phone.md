# Reader on a slow phone (2026-12-01)

Scheduled workforce session (Claude Code, unattended), issue #274.

## Produced
- `tools/perf_reader.mjs`: measures the reader cold on a throttled mobile profile (390x844 @3x, CPU 4x, 150 ms / 1.6 Mbit/s) with the repo's CDP client and silent Chrome launch; attaches the reader's image worker so its fetches are throttled and counted. Reports bytes, largest image, time to first readable page, layout shift, font timing and any image drawn above true size.
- `tools/image_tiers.py sizes` / `verify-sizes`: 480 px and 800 px copies of every `p/` scan (`site/img/p480/`, `site/img/p800/`, `images-sizes.json`), at the scans' own JPEG settings; `tools/check.py` verifies them (stdlib) and lists them as site references.
- `site/index.html`: `srcset`/`sizes` and `width`/`height` on scan images; canvas page sprites cut from a copy only when it is at least as large; the hidden canvas's atlases wait for a deep-linked page's scan; thumbnails paint only near the screen and a study link uses the page's own small scan; font preloaded with `font-display: swap`.
- `docs/performance.md` with before/after (reports in `docs/performance/`); size-tier section in `docs/image-tiers.md`.
- Tests: `tests/reader-sizes.test.mjs`, `tests/test_image_sizes.py`.
- Result (device scale 3): page by link readable 4.40 s to 3.40 s; study view 5.42 s to 3.21 s and 2.97 MB to 1.99 MB; layout shift 0.0003 to 0; constellation unchanged (bound by its line atlases).

## Author decisions
- None new in this session.

## Plan / next steps
- Suggestion (Claude): the constellation's first frame waits for 1.6 MB of line atlases; a lower-resolution first atlas would make it readable sooner but changes what the first frame shows, so it needs the author's view first.

## Status
- Pull request for #274; nothing posted, no poem line, sort, `release/public.json` or `exports/` changed.
