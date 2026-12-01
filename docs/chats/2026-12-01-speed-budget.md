# Speed budget for the reader and the public site (JHW #391)

Cloud worker session for issue #391: measure the reader and the built public site on a throttled
phone, fix the worst offenders, and hold both to a budget in the local gate.

## Produced

- `tools/speed_budget.mjs` and `tools/speed-budget.json`: the reader (`site/`) and a public build
  (made in a temporary directory for `p001` only; nothing written to the repository) measured with
  `tools/perf_reader.mjs` on the slow-phone profile and compared with per-scenario limits on
  first paint, time to readable, bytes, requests, largest image, layout shift, failed requests
  and images above true size. Exit 1 over budget, 2 for a malformed budget.
- `tools/ci_local.py`: new suite `speed-budget` (`tests/speed-budget.test.mjs`, about 80 s;
  skipped with its reason when Chrome is missing). Unit tests: `tests/speed-budget-unit.test.mjs`
  (in node-tests), `tests/test_ci_local.py`.
- `tools/build_public.py`: the embedded handwriting-font rule moves, unchanged, out of the page's
  first stylesheet to just before the first script (`defer_embedded_font_faces`); the preload of a
  font file the build re-embeds and does not ship is removed (`drop_font_preloads`). Tests in
  `tests/test_build_public.py`.
- `tools/perf_reader.mjs`: no longer waits out its 90 s timeout on `blob:` worker scripts (four
  scenarios: 6 min to about 55 s); reports first paint; works on a public build (scans by page
  box, renamed font); finds the test Chromium; exports `measureSite()`.
- Result, public build, median of 3: first paint 0.46–0.48 s to 0.29–0.32 s in every scenario,
  one failed request fewer, readable times and bytes unchanged. Reader unchanged.
- `docs/performance.md` "Speed budget (JHW #391)"; reports in `docs/performance/2026-12-01-391-*.json`.

## Author decisions

None stated in this session. The issue text (#391) set the requirement.

## Plan / next steps

- Suggestion: the constellation's line atlases (1.6 MB) remain the reader's largest cost; a
  smaller first atlas changes the first frame and needs the author's view (as recorded under #274).
- Suggestion: serving the public font as a hashed file would take about 32 KB off the public
  page; it reverses the standalone-page choice in `build_public.py` and touches `post_poem.py`.
- Suggestion: five reader modules and three data files (`pools.json`, `redirects.json`, `translations.json`) are not written into a public build and fail on every load;
  whether the public site carries those layers is a content decision.

## Status

`python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request. No
release list, export, review, sort or poem line was changed.
